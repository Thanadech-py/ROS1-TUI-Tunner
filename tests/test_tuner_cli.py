"""Offscreen PyQt5 unit tests for scripts/tuner GUI startup error handling."""

from importlib.machinery import SourceFileLoader
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from typing import Any, List, Optional
from unittest.mock import patch

from PyQt5.QtWidgets import QApplication

from ros1_tui_tunner.ros_backend import NodeTarget
from ros1_tui_tunner.tui_app import parse_cli_args


_APP: Optional[QApplication] = None


def setUpModule() -> None:
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _load_tuner_module() -> Any:
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    path = os.path.join(repo_root, "scripts", "tuner")
    stub_rospy = types.SimpleNamespace(
        myargv=lambda argv=None: list(argv or []),
        init_node=lambda *args, **kwargs: None,
        get_param=lambda _key, default=None: default,
    )
    with patch.dict(sys.modules, {"rospy": stub_rospy}):
        loader = SourceFileLoader("tuner_gui_test_mod", path)
        spec = importlib.util.spec_from_file_location("tuner_gui_test_mod", path, loader=loader)
        assert spec is not None
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        mod.rospy = stub_rospy
    return mod


class TestTunerGuiStartup(unittest.TestCase):
    def _run_launch_gui(self, tuner_mod: Any, cli_args: List[str]) -> Any:
        from ros1_tui_tunner.ui.main_window import MainWindow

        captured: List[MainWindow] = []
        orig_init = MainWindow.__init__

        def _capture_init(win_self: MainWindow, *args: Any, **kwargs: Any) -> None:
            orig_init(win_self, *args, **kwargs)
            captured.append(win_self)

        args = parse_cli_args(["--gui"] + cli_args)
        with patch.object(MainWindow, "__init__", _capture_init), patch.object(
            QApplication, "exec_", return_value=0
        ):
            rc = tuner_mod._launch_gui(args)
        self.assertEqual(rc, 0)
        self.assertEqual(len(captured), 1)
        window = captured[0]
        QApplication.processEvents()
        return window

    def test_launch_gui_surfaces_error_when_node_yaml_fails_to_load(self) -> None:
        tuner_mod = _load_tuner_module()
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_yaml = os.path.join(tmp_dir, "bad.yaml")
            with open(bad_yaml, "w", encoding="utf-8") as handle:
                handle.write(":::invalid: [yaml\n")

            reload_node = NodeTarget("/lidar_node", "/lidar_node/reload_params", bad_yaml, mode="reload_params")
            with patch.object(
                tuner_mod.RospyBackend, "discover_tunable_nodes", return_value=[reload_node]
            ):
                window = self._run_launch_gui(tuner_mod, ["--node", "/lidar_node"])

            try:
                self.assertEqual(window.status_pill.text(), "ERROR")
                self.assertEqual(window.status_pill.property("state"), "error")
                self.assertIn("/lidar_node", window.status_message_label.text())
            finally:
                window.close()

    def test_launch_gui_surfaces_error_when_target_node_not_discovered(self) -> None:
        tuner_mod = _load_tuner_module()

        with patch.object(tuner_mod.RospyBackend, "discover_tunable_nodes", return_value=[]):
            window = self._run_launch_gui(tuner_mod, ["--node", "/unknown"])

        try:
            self.assertEqual(window.status_pill.text(), "ERROR")
            self.assertEqual(window.status_pill.property("state"), "error")
            self.assertIn("/unknown", window.status_message_label.text())
        finally:
            window.close()

    def test_launch_gui_surfaces_error_on_config_load_failure(self) -> None:
        tuner_mod = _load_tuner_module()
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_yaml = os.path.join(tmp_dir, "bad.yaml")
            with open(bad_yaml, "w", encoding="utf-8") as handle:
                handle.write(":::invalid: [yaml\n")

            with patch.object(tuner_mod.RospyBackend, "discover_tunable_nodes", return_value=[]):
                window = self._run_launch_gui(tuner_mod, ["--config", bad_yaml])

            try:
                self.assertEqual(window.status_pill.text(), "ERROR")
                self.assertEqual(window.status_pill.property("state"), "error")
                self.assertIn("bad.yaml", window.status_message_label.text())
            finally:
                window.close()

    def test_launch_gui_surfaces_error_on_node_and_config_discovery_failure(self) -> None:
        tuner_mod = _load_tuner_module()
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_yaml = os.path.join(tmp_dir, "ok.yaml")
            with open(cfg_yaml, "w", encoding="utf-8") as handle:
                handle.write("gain: 1.0\n")

            with patch.object(
                tuner_mod.RospyBackend,
                "discover_tunable_nodes",
                side_effect=RuntimeError("ROS master unreachable"),
            ):
                window = self._run_launch_gui(
                    tuner_mod, ["--node", "/lidar_node", "--config", cfg_yaml]
                )

            try:
                self.assertEqual(window.status_pill.text(), "ERROR")
                self.assertEqual(window.status_pill.property("state"), "error")
                self.assertIn("ROS master unreachable", window.status_message_label.text())
            finally:
                window.close()

    def test_launch_gui_surfaces_error_on_single_target_auto_open_failure(self) -> None:
        tuner_mod = _load_tuner_module()
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg_yaml = os.path.join(tmp_dir, "ok.yaml")
            with open(cfg_yaml, "w", encoding="utf-8") as handle:
                handle.write("gain: 1.0\n")

            reload_node = NodeTarget("/lidar_node", "/lidar_node/reload_params", cfg_yaml, mode="reload_params")
            with patch.object(
                tuner_mod.RospyBackend, "discover_tunable_nodes", return_value=[reload_node]
            ), patch.object(
                tuner_mod,
                "build_state_from_config",
                side_effect=RuntimeError("Service call failed"),
            ):
                window = self._run_launch_gui(tuner_mod, [])

            try:
                self.assertEqual(window.status_pill.text(), "ERROR")
                self.assertEqual(window.status_pill.property("state"), "error")
                self.assertIn("Service call failed", window.status_message_label.text())
            finally:
                window.close()

    def test_launch_gui_surfaces_error_when_reload_node_has_no_config_file(self) -> None:
        tuner_mod = _load_tuner_module()
        reload_node = NodeTarget("/lidar_node", "/lidar_node/reload_params", None, mode="reload_params")

        with patch.object(
            tuner_mod.RospyBackend, "discover_tunable_nodes", return_value=[reload_node]
        ):
            window = self._run_launch_gui(tuner_mod, ["--node", "/lidar_node"])

        try:
            self.assertEqual(window.status_pill.text(), "ERROR")
            self.assertEqual(window.status_pill.property("state"), "error")
            self.assertIn("/lidar_node", window.status_message_label.text())
        finally:
            window.close()
