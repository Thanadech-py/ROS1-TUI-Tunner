from importlib.machinery import SourceFileLoader
import importlib.util
import os
import sys
import types

from ros1_tui_tunner.ros_backend import NodeTarget
from ros1_tui_tunner.tui_app import (
    build_state_from_config,
    compute_scroll_offset,
    filter_tui_targets,
    format_display_row,
    parse_cli_args,
    resolve_ui_mode,
)
from ros1_tui_tunner.tuner_state import DisplayRow
from ros1_tui_tunner.yaml_store import ParamEntry


class StubLiveBackend:
    def __init__(self, live_values):
        self.live_values = live_values

    def fetch_live_values(self, namespace, entries):
        return dict(self.live_values)

    def set_and_reload(self, namespace, updates):
        return True, "ok"


def test_build_state_from_config_applies_live_ros_overrides(tmp_path):
    cfg = tmp_path / "node.yaml"
    cfg.write_text("clustering:\n  eps: 0.06\n  min_pts: 3\n", encoding="utf-8")
    backend = StubLiveBackend({"clustering/eps": 0.09})

    state = build_state_from_config("/earthblock_detection", str(cfg), backend)
    assert state.entries[0].value == 0.09
    assert state.entries[0].original_value == 0.06
    assert state.has_unsaved_changes() is True
    assert state.entries[1].value == 3


def test_format_display_row_and_scroll_offset():
    entry = ParamEntry(("clustering", "eps"), "clustering/eps", "eps", "clustering", 0.06, 0.06, "float")
    group_line = format_display_row(DisplayRow("group", "clustering"), collapsed=False, width=60)
    param_line = format_display_row(DisplayRow("param", "clustering", entry), collapsed=False, width=60)

    assert "clustering/" in group_line
    assert "eps" in param_line
    assert "0.06" in param_line
    assert compute_scroll_offset(selected=15, current_offset=0, viewport_height=10) == 6
    assert compute_scroll_offset(selected=2, current_offset=5, viewport_height=10) == 2


def test_parse_cli_args_accepts_flags():
    ns = parse_cli_args(["--node", "/skyblock_detection", "--config", "/tmp/sky.yaml"])
    assert ns.node == "/skyblock_detection"
    assert ns.config == "/tmp/sky.yaml"


def test_format_display_row_renders_zero_and_small_floats_cleanly():
    zero_entry = ParamEntry(("pose", "yaw_offset_rad"), "pose/yaw_offset_rad", "yaw_offset_rad", "pose", 0.0, 0.0, "float")
    neg_zero_entry = ParamEntry(("pose", "yaw_offset_rad"), "pose/yaw_offset_rad", "yaw_offset_rad", "pose", -0.0, -0.0, "float")
    small_entry = ParamEntry(("pose", "tiny"), "pose/tiny", "tiny", "pose", 1e-5, 1e-5, "float")

    zero_line = format_display_row(DisplayRow("param", "pose", zero_entry), collapsed=False, width=80)
    neg_zero_line = format_display_row(DisplayRow("param", "pose", neg_zero_entry), collapsed=False, width=80)
    small_line = format_display_row(DisplayRow("param", "pose", small_entry), collapsed=False, width=80)

    assert " 0.0 " in zero_line
    assert " .0 " not in zero_line
    assert " 0.0 " in neg_zero_line
    assert "-.0" not in neg_zero_line
    assert "1.0e-05" in small_line or "0.00001" in small_line


def test_parse_cli_args_supports_tui_and_gui_flags():
    assert parse_cli_args([]).ui == "ask"
    assert parse_cli_args(["--tui"]).ui == "tui"
    assert parse_cli_args(["--gui"]).ui == "gui"
    assert parse_cli_args(["--ui", "tui"]).ui == "tui"
    assert parse_cli_args(["--ui", "gui"]).ui == "gui"
    assert parse_cli_args(["--ui", "ask"]).ui == "ask"


def test_resolve_ui_mode_respects_prompt_default_ssh_and_lazy_fallback():
    # Pressing Enter over SSH or without DISPLAY picks TUI
    assert resolve_ui_mode("ask", has_display=True, is_ssh=True, pyqt_available=True, input_fn=lambda _: "") == "tui"
    assert resolve_ui_mode("ask", has_display=False, is_ssh=False, pyqt_available=True, input_fn=lambda _: "") == "tui"
    assert resolve_ui_mode("ask", has_display=True, is_ssh=False, pyqt_available=False, input_fn=lambda _: "") == "tui"

    # Pressing Enter on Desktop with DISPLAY + PyQt5 picks GUI
    assert resolve_ui_mode("ask", has_display=True, is_ssh=False, pyqt_available=True, input_fn=lambda _: "") == "gui"

    # Explicit numeric choice at prompt
    assert resolve_ui_mode("ask", has_display=True, is_ssh=True, pyqt_available=True, input_fn=lambda _: "2") == "gui"
    assert resolve_ui_mode("ask", has_display=True, is_ssh=False, pyqt_available=True, input_fn=lambda _: "1") == "tui"

    # Choosing GUI without DISPLAY or PyQt5 falls back cleanly to TUI
    assert resolve_ui_mode("gui", has_display=False, is_ssh=False, pyqt_available=True) == "tui"
    assert resolve_ui_mode("ask", has_display=False, is_ssh=False, pyqt_available=True, input_fn=lambda _: "2") == "tui"
    assert resolve_ui_mode("gui", has_display=True, is_ssh=False, pyqt_available=False) == "tui"

    # Explicit --tui never prompts
    def _fail_input(_prompt):
        raise AssertionError("input_fn should not be called for --tui")

    assert resolve_ui_mode("tui", has_display=True, is_ssh=False, pyqt_available=True, input_fn=_fail_input) == "tui"


def test_filter_tui_targets_keeps_only_reload_params_nodes():
    targets = [
        NodeTarget("/cam_driver", "/cam_driver/set_parameters", None, mode="dynamic_reconfigure"),
        NodeTarget("/earthblock", "/earthblock/reload_params", "/tmp/earth.yaml", mode="reload_params"),
        NodeTarget("/legacy", "/legacy/reload_params", None),
    ]
    filtered = filter_tui_targets(targets)
    assert [t.namespace for t in filtered] == ["/earthblock", "/legacy"]
    assert all(t.mode == "reload_params" for t in filtered)


def test_tui_app_does_not_eagerly_import_pyqt5():
    assert "PyQt5" not in sys.modules
    assert "ros1_tui_tunner.ui" not in sys.modules


def _load_script_module(name, filename):
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(repo_root, "scripts", filename)
    loader = SourceFileLoader(name, path)
    spec = importlib.util.spec_from_file_location(name, path, loader=loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def test_tuner_script_tui_mode_never_imports_pyqt5(monkeypatch):
    stub_rospy = types.SimpleNamespace(
        myargv=lambda argv=None: list(argv or []),
        init_node=lambda *args, **kwargs: None,
        get_param=lambda _key, default=None: default,
    )
    monkeypatch.setitem(sys.modules, "rospy", stub_rospy)
    tuner_mod = _load_script_module("test_tuner_cli", "tuner")

    called = {}
    monkeypatch.setattr(tuner_mod.RospyBackend, "discover_tunable_nodes", lambda self: [])
    monkeypatch.setattr(
        tuner_mod.curses,
        "wrapper",
        lambda fn, initial_state, backend: called.update({"fn": fn, "state": initial_state}),
    )

    rc = tuner_mod.main(["--tui"])
    assert rc == 0
    assert called["fn"] is tuner_mod.run_tui
    assert "PyQt5" not in sys.modules
    assert "ros1_tui_tunner.ui" not in sys.modules


def test_tuner_gui_script_loads_tuner_entrypoint(monkeypatch):
    stub_rospy = types.SimpleNamespace(
        myargv=lambda argv=None: list(argv or []),
        init_node=lambda *args, **kwargs: None,
        get_param=lambda _key, default=None: default,
    )
    monkeypatch.setitem(sys.modules, "rospy", stub_rospy)
    tuner_gui_mod = _load_script_module("test_tuner_gui_cli", "tuner_gui")
    loaded = tuner_gui_mod._load_tuner_module()
    assert callable(loaded.main)
