"""Offscreen PyQt5 unit tests for ui.main_window."""

import os
import tempfile
import time
import unittest
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import patch

import yaml
from PyQt5.QtCore import Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QMessageBox

from ros1_tui_tunner.ros_backend import NodeTarget, ParamBackend
from ros1_tui_tunner.tuner_state import TunerState
from ros1_tui_tunner.ui.main_window import MainWindow
from ros1_tui_tunner.ui.theme import DARK_THEME_QSS
from ros1_tui_tunner.yaml_store import ParamEntry, load_yaml_entries


_APP: Optional[QApplication] = None


def setUpModule() -> None:
    global _APP
    _APP = QApplication.instance() or QApplication([])
    _APP.setStyleSheet(DARK_THEME_QSS)


class _StubBackend(ParamBackend):
    def __init__(
        self,
        nodes: Optional[List[NodeTarget]] = None,
        dynrec_entries: Optional[List[ParamEntry]] = None,
        reload_result: Tuple[bool, str] = (True, "ok"),
    ) -> None:
        self.nodes = list(nodes or [])
        self.dynrec_entries = list(dynrec_entries or [])
        self.reload_result = reload_result
        self.set_and_reload_calls: List[Tuple[str, Dict[str, Any], str]] = []

    def discover_tunable_nodes(self) -> List[NodeTarget]:
        return list(self.nodes)

    def fetch_live_values(self, namespace: str, entries: List[ParamEntry]) -> Dict[str, Any]:
        return {}

    def load_dynamic_reconfigure_entries(self, namespace: str) -> List[ParamEntry]:
        return list(self.dynrec_entries)

    def set_and_reload(
        self, namespace: str, updates: Dict[str, Any], mode: str = "reload_params"
    ) -> Tuple[bool, str]:
        self.set_and_reload_calls.append((namespace, dict(updates), mode))
        return self.reload_result


def _wait_until(predicate: Any, timeout_ms: int = 400) -> bool:
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        QTest.qWait(10)
    QApplication.processEvents()
    return bool(predicate())


class TestMainWindow(unittest.TestCase):
    def test_main_window_debounces_rapid_edits_into_single_backend_push(self) -> None:
        entries = [
            ParamEntry(
                key_path=("clustering", "eps"),
                dotted_key="clustering/eps",
                name="eps",
                group="clustering",
                value=0.2,
                original_value=0.2,
                value_type="float",
                min_val=0.0,
                max_val=1.0,
                description="Cluster radius",
            ),
            ParamEntry(
                key_path=("clustering", "min_pts"),
                dotted_key="clustering/min_pts",
                name="min_pts",
                group="clustering",
                value=3,
                original_value=3,
                value_type="int",
                min_val=1.0,
                max_val=20.0,
            ),
        ]
        backend = _StubBackend(reload_result=(True, "Reloaded 2 params"))
        state = TunerState("/lidar_node", "", entries, backend)
        window = MainWindow(backend, initial_state=state, initial_mode="reload_params")
        window.show()
        QApplication.processEvents()

        eps_card = window.cards_by_key["clustering/eps"]
        min_pts_card = window.cards_by_key["clustering/min_pts"]

        # Rapid edits should coalesce into a single debounced backend push.
        eps_card.spinbox.setValue(0.30)
        eps_card.spinbox.setValue(0.45)
        eps_card.spinbox.setValue(0.55)
        min_pts_card.spinbox.setValue(5)

        self.assertEqual(len(backend.set_and_reload_calls), 0)
        self.assertFalse(window.modified_count_badge.isHidden())
        self.assertEqual(window.modified_count_badge.text(), "2 modified")

        flushed = _wait_until(lambda: len(backend.set_and_reload_calls) == 1, timeout_ms=500)
        self.assertTrue(flushed)
        self.assertEqual(len(backend.set_and_reload_calls), 1)
        ns, updates, mode = backend.set_and_reload_calls[0]
        self.assertEqual(ns, "/lidar_node")
        self.assertEqual(mode, "reload_params")
        self.assertAlmostEqual(float(updates["clustering/eps"]), 0.55, places=4)
        self.assertEqual(updates["clustering/min_pts"], 5)
        self.assertEqual(window.status_pill.text(), "LIVE")
        self.assertEqual(window.status_pill.property("state"), "live")

        # Backend failure flips status pill to ERROR cleanly.
        backend.reload_result = (False, "Service timeout")
        eps_card.spinbox.setValue(0.65)
        errored = _wait_until(lambda: len(backend.set_and_reload_calls) == 2, timeout_ms=500)
        self.assertTrue(errored)
        self.assertEqual(window.status_pill.text(), "ERROR")
        self.assertEqual(window.status_pill.property("state"), "error")
        self.assertIn("Service timeout", window.status_message_label.text())

        with patch.object(QMessageBox, "question", return_value=QMessageBox.Discard):
            window.close()

    def test_main_window_search_and_shortcuts(self) -> None:
        entries = [
            ParamEntry(
                key_path=("clustering", "eps"),
                dotted_key="clustering/eps",
                name="eps",
                group="clustering",
                value=0.2,
                original_value=0.2,
                value_type="float",
            ),
            ParamEntry(
                key_path=("clustering", "min_pts"),
                dotted_key="clustering/min_pts",
                name="min_pts",
                group="clustering",
                value=4,
                original_value=4,
                value_type="int",
            ),
            ParamEntry(
                key_path=("ground", "z_threshold"),
                dotted_key="ground/z_threshold",
                name="z_threshold",
                group="ground",
                value=-0.15,
                original_value=-0.15,
                value_type="float",
            ),
        ]
        backend = _StubBackend()
        state = TunerState("/lidar_node", "", entries, backend)
        window = MainWindow(backend, initial_state=state)
        window.show()
        QApplication.setActiveWindow(window)
        QApplication.processEvents()

        # Ctrl+F focuses the search box.
        window.revert_button.setFocus()
        QApplication.processEvents()
        QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
        QApplication.processEvents()
        self.assertTrue(window.search_input.hasFocus())

        # Filtering by "eps" hides non-matching cards and empty groups.
        window.search_input.setText("eps")
        QApplication.processEvents()
        self.assertFalse(window.cards_by_key["clustering/eps"].isHidden())
        self.assertTrue(window.cards_by_key["clustering/min_pts"].isHidden())
        self.assertTrue(window.cards_by_key["ground/z_threshold"].isHidden())
        self.assertFalse(window.group_sections["clustering"].isHidden())
        self.assertTrue(window.group_sections["ground"].isHidden())

        # Clearing search restores all cards and groups.
        window.search_input.clear()
        QApplication.processEvents()
        self.assertFalse(window.cards_by_key["clustering/min_pts"].isHidden())
        self.assertFalse(window.cards_by_key["ground/z_threshold"].isHidden())
        self.assertFalse(window.group_sections["ground"].isHidden())

        # Collapse All / Expand All toggle group bodies cleanly.
        window.collapse_all_button.click()
        QApplication.processEvents()
        self.assertTrue(window.group_bodies["clustering"].isHidden())
        self.assertTrue(window.group_bodies["ground"].isHidden())

        # Clicking a group in the sidebar expands it and jumps cleanly.
        ground_item = window.groups_list.item(1)
        self.assertEqual(ground_item.data(Qt.UserRole), "ground")
        window.groups_list.itemClicked.emit(ground_item)
        QApplication.processEvents()
        self.assertFalse(window.group_bodies["ground"].isHidden())
        self.assertEqual(window.active_group, "ground")

        window.expand_all_button.click()
        QApplication.processEvents()
        self.assertFalse(window.group_bodies["clustering"].isHidden())

        window.close()

    def test_main_window_handles_missing_config_path_on_save(self) -> None:
        entries = [
            ParamEntry(
                key_path=("gain",),
                dotted_key="gain",
                name="gain",
                group="(root)",
                value=1.0,
                original_value=1.0,
                value_type="float",
            )
        ]
        node = NodeTarget(
            namespace="/dyn_node",
            service_name="/dyn_node/set_parameters",
            config_file=None,
            mode="dynamic_reconfigure",
        )
        backend = _StubBackend(nodes=[node], dynrec_entries=entries)
        state = TunerState("/dyn_node", "", entries, backend)
        window = MainWindow(backend, initial_state=state, initial_mode="dynamic_reconfigure")
        window.show()
        QApplication.processEvents()

        window.cards_by_key["gain"].spinbox.setValue(2.5)
        QApplication.processEvents()

        # Clicking Save with empty config_path does not crash or raise.
        window.save_button.click()
        QApplication.processEvents()
        self.assertTrue(state.has_unsaved_changes())
        self.assertIn("Save As", window.status_message_label.text())

        # Save As... writes clean YAML to a new path and clears dirty state.
        with tempfile.TemporaryDirectory() as tmp_dir:
            export_path = os.path.join(tmp_dir, "dyn_export.yaml")
            saved = window.save_yaml_as(export_path)
            self.assertTrue(saved)
            self.assertEqual(state.config_path, export_path)
            self.assertFalse(state.has_unsaved_changes())
            self.assertTrue(window.modified_count_badge.isHidden())
            with open(export_path, "r", encoding="utf-8") as handle:
                data = yaml.safe_load(handle)
            self.assertAlmostEqual(float(data["gain"]), 2.5, places=4)

        window.close()

    def test_main_window_revert_restores_cards_and_pushes_backend(self) -> None:
        yaml_text = (
            "# Tuning config\n"
            "clustering:\n"
            "  eps: 0.2 # radius\n"
            "flags:\n"
            "  debug: false\n"
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            yaml_path = os.path.join(tmp_dir, "params.yaml")
            with open(yaml_path, "w", encoding="utf-8") as handle:
                handle.write(yaml_text)

            entries = load_yaml_entries(yaml_path)
            backend = _StubBackend()
            state = TunerState("/lidar_node", yaml_path, entries, backend)
            window = MainWindow(backend, initial_state=state)
            window.show()
            QApplication.processEvents()

            eps_card = window.cards_by_key["clustering/eps"]
            debug_card = window.cards_by_key["flags/debug"]

            eps_card.spinbox.setValue(0.8)
            debug_card.checkbox.click()
            QApplication.processEvents()
            self.assertTrue(state.has_unsaved_changes())

            # Close prompt returns Cancel -> keeps window open.
            with patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
                window.close()
                self.assertTrue(window.isVisible())

            # Revert All cancels any pending debounce, restores card widgets, and pushes originals.
            backend.set_and_reload_calls.clear()
            window.revert_button.click()
            QApplication.processEvents()

            self.assertAlmostEqual(float(eps_card.spinbox.value()), 0.2, places=4)
            self.assertFalse(debug_card.checkbox.isChecked())
            self.assertFalse(state.has_unsaved_changes())
            self.assertTrue(eps_card.modified_badge.isHidden())
            self.assertTrue(window.modified_count_badge.isHidden())

            self.assertEqual(len(backend.set_and_reload_calls), 1)
            ns, updates, mode = backend.set_and_reload_calls[0]
            self.assertEqual(ns, "/lidar_node")
            self.assertEqual(mode, "reload_params")
            self.assertAlmostEqual(float(updates["clustering/eps"]), 0.2, places=4)
            self.assertIs(updates["flags/debug"], False)

            # Wait past debounce interval to confirm no stale edit flushes after revert.
            QTest.qWait(100)
            QApplication.processEvents()
            self.assertEqual(len(backend.set_and_reload_calls), 1)

            # Clean window closes without prompting.
            with patch.object(QMessageBox, "question") as mock_q:
                window.close()
                mock_q.assert_not_called()

    def test_main_window_node_list_and_ctrl_s_save(self) -> None:
        yaml_text = (
            "# Node config\n"
            "clustering:\n"
            "  eps: 0.2 # radius\n"
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            yaml_path = os.path.join(tmp_dir, "node.yaml")
            with open(yaml_path, "w", encoding="utf-8") as handle:
                handle.write(yaml_text)

            nodes = [
                NodeTarget("/lidar_node", "/lidar_node/reload_params", yaml_path, mode="reload_params"),
                NodeTarget("/dyn_node", "/dyn_node/set_parameters", None, mode="dynamic_reconfigure"),
            ]
            dyn_entries = [
                ParamEntry(
                    key_path=("gain",),
                    dotted_key="gain",
                    name="gain",
                    group="(root)",
                    value=1.5,
                    original_value=1.5,
                    value_type="float",
                )
            ]
            backend = _StubBackend(nodes=nodes, dynrec_entries=dyn_entries)
            window = MainWindow(backend)
            window.show()
            QApplication.setActiveWindow(window)
            QApplication.processEvents()

            self.assertEqual(window.nodes_list.count(), 2)
            self.assertEqual(window.nodes_list.item(0).text(), "/lidar_node [reload]")
            self.assertEqual(window.nodes_list.item(1).text(), "/dyn_node [dynrec]")

            # Clicking reload node loads its YAML entries.
            window.nodes_list.itemClicked.emit(window.nodes_list.item(0))
            QApplication.processEvents()
            self.assertIn("clustering/eps", window.cards_by_key)

            # Edit and save via Ctrl+S shortcut, preserving comments.
            window.cards_by_key["clustering/eps"].spinbox.setValue(0.35)
            QApplication.processEvents()
            QTest.keyClick(window, Qt.Key_S, Qt.ControlModifier)
            QApplication.processEvents()
            self.assertFalse(window._state.has_unsaved_changes())
            with open(yaml_path, "r", encoding="utf-8") as handle:
                saved_text = handle.read()
            self.assertIn("# Node config", saved_text)
            self.assertIn("# radius", saved_text)
            self.assertIn("0.35", saved_text)

            # Clicking dynrec node loads dynamic_reconfigure entries without YAML.
            window.nodes_list.itemClicked.emit(window.nodes_list.item(1))
            QApplication.processEvents()
            self.assertIn("gain", window.cards_by_key)
            self.assertEqual(window._current_mode, "dynamic_reconfigure")

            window.close()


if __name__ == "__main__":
    unittest.main()
