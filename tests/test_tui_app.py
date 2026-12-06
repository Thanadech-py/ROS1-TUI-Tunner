from yaml_param_tuner.ros_backend import NodeTarget
from yaml_param_tuner.tui_app import (
    build_state_from_config,
    compute_scroll_offset,
    format_display_row,
    parse_cli_args,
)
from yaml_param_tuner.tuner_state import DisplayRow
from yaml_param_tuner.yaml_store import ParamEntry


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
