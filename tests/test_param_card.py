"""Offscreen PyQt5 unit tests for ui.theme and ui.param_card."""

import unittest
from typing import Any, List, Optional, Tuple

from PyQt5.QtWidgets import QApplication, QDoubleSpinBox, QSpinBox

from ros1_tui_tunner.ui.param_card import ParamCard
from ros1_tui_tunner.ui.theme import DARK_THEME_QSS, make_svg_icon
from ros1_tui_tunner.yaml_store import ParamEntry


_APP: Optional[QApplication] = None


def setUpModule() -> None:
    global _APP
    _APP = QApplication.instance() or QApplication([])
    _APP.setStyleSheet(DARK_THEME_QSS)


class TestParamCard(unittest.TestCase):
    def test_param_card_slider_sync_avoids_duplicate_signals(self) -> None:
        entry = ParamEntry(
            key_path=("clustering", "eps"),
            dotted_key="clustering/eps",
            name="eps",
            group="clustering",
            value=0.2,
            original_value=0.2,
            value_type="float",
            min_val=0.0,
            max_val=1.0,
            description="Cluster radius in meters",
        )
        card = ParamCard(entry)
        self.assertIsInstance(card.spinbox, QDoubleSpinBox)

        emitted: List[Tuple[str, Any]] = []
        card.value_changed.connect(lambda k, v: emitted.append((k, v)))

        # Dragging slider emits exactly one value_changed signal and syncs spinbox.
        card.slider.setValue(500)
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0][0], "clustering/eps")
        self.assertAlmostEqual(float(emitted[0][1]), 0.5, places=4)
        self.assertAlmostEqual(card.spinbox.value(), 0.5, places=4)
        self.assertAlmostEqual(float(entry.value), 0.5, places=4)
        self.assertFalse(card.modified_badge.isHidden())
        self.assertTrue(card.reset_button.isEnabled())

        # Editing spinbox emits exactly one signal and syncs slider.
        card.spinbox.setValue(0.25)
        self.assertEqual(len(emitted), 2)
        self.assertAlmostEqual(float(emitted[1][1]), 0.25, places=4)
        self.assertEqual(card.slider.value(), 250)

        # Exceeding max in spinbox auto-expands bounds cleanly.
        card.spinbox.setValue(4.0)
        self.assertEqual(len(emitted), 3)
        self.assertAlmostEqual(float(emitted[2][1]), 4.0, places=4)
        self.assertEqual(card.slider.value(), 1000)
        self.assertGreaterEqual(float(card.max_edit.text()), 4.0)

        # Programmatic set_value updates UI without emitting signals.
        card.set_value(0.2)
        self.assertEqual(len(emitted), 3)
        self.assertAlmostEqual(card.spinbox.value(), 0.2, places=4)
        self.assertAlmostEqual(float(entry.value), 0.2, places=4)
        self.assertTrue(card.modified_badge.isHidden())
        self.assertFalse(card.reset_button.isEnabled())

        # Integer entry uses QSpinBox and emits int values cleanly.
        int_entry = ParamEntry(
            key_path=("clustering", "min_pts"),
            dotted_key="clustering/min_pts",
            name="min_pts",
            group="clustering",
            value=3,
            original_value=3,
            value_type="int",
            min_val=0.0,
            max_val=10.0,
        )
        int_card = ParamCard(int_entry)
        self.assertIsInstance(int_card.spinbox, QSpinBox)
        int_emitted: List[Tuple[str, Any]] = []
        int_card.value_changed.connect(lambda k, v: int_emitted.append((k, v)))
        int_card.slider.setValue(700)
        self.assertEqual(len(int_emitted), 1)
        self.assertEqual(int_emitted[0], ("clustering/min_pts", 7))
        self.assertIs(type(int_emitted[0][1]), int)
        # Moving within the same integer bucket does not emit duplicate signals.
        int_card.slider.setValue(701)
        self.assertEqual(len(int_emitted), 1)

    def test_param_card_rejects_inverted_bounds_without_zero_division(self) -> None:
        entry = ParamEntry(
            key_path=("pose", "gain"),
            dotted_key="pose/gain",
            name="gain",
            group="pose",
            value=0.5,
            original_value=0.5,
            value_type="float",
            min_val=0.0,
            max_val=1.0,
        )
        card = ParamCard(entry)
        orig_min = card.min_edit.text()
        orig_max = card.max_edit.text()

        # Min > Max reverts safely.
        card.min_edit.setText("2.0")
        card.min_edit.editingFinished.emit()
        self.assertEqual(card.min_edit.text(), orig_min)
        self.assertEqual(card.max_edit.text(), orig_max)

        # Min == Max reverts safely without zero division.
        card.min_edit.setText("1.0")
        card.min_edit.editingFinished.emit()
        self.assertEqual(card.min_edit.text(), orig_min)

        # Non-finite / non-numeric input reverts safely.
        card.max_edit.setText("nan")
        card.max_edit.editingFinished.emit()
        self.assertEqual(card.max_edit.text(), orig_max)

        # Direct set_bounds rejects invalid bounds safely.
        card.set_bounds(5.0, 2.0)
        card.set_bounds(1.0, 1.0)
        self.assertEqual(card.min_edit.text(), orig_min)
        self.assertEqual(card.max_edit.text(), orig_max)

        # Slider remains usable with original valid bounds.
        self.assertTrue(card.slider.isEnabled())
        card.slider.setValue(800)
        self.assertAlmostEqual(float(entry.value), 0.8, places=4)

    def test_param_card_reset_button_restores_original_value(self) -> None:
        entry = ParamEntry(
            key_path=("clustering", "eps"),
            dotted_key="clustering/eps",
            name="eps",
            group="clustering",
            value=0.06,
            original_value=0.06,
            value_type="float",
            min_val=0.0,
            max_val=1.0,
        )
        card = ParamCard(entry)
        self.assertFalse(card.reset_button.isEnabled())
        self.assertTrue(card.modified_badge.isHidden())

        emitted: List[Tuple[str, Any]] = []
        card.value_changed.connect(lambda k, v: emitted.append((k, v)))

        card.spinbox.setValue(0.18)
        self.assertTrue(card.reset_button.isEnabled())
        self.assertFalse(card.modified_badge.isHidden())

        emitted.clear()
        card.reset_button.click()
        self.assertAlmostEqual(float(entry.value), 0.06, places=4)
        self.assertAlmostEqual(card.spinbox.value(), 0.06, places=4)
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0][0], "clustering/eps")
        self.assertAlmostEqual(float(emitted[0][1]), 0.06, places=4)
        self.assertFalse(card.reset_button.isEnabled())
        self.assertTrue(card.modified_badge.isHidden())

    def test_param_card_supports_bool_str_and_readonly_entries(self) -> None:
        # Bool entry
        bool_entry = ParamEntry(
            key_path=("flags", "debug"),
            dotted_key="flags/debug",
            name="debug",
            group="flags",
            value=False,
            original_value=False,
            value_type="bool",
        )
        bool_card = ParamCard(bool_entry)
        bool_emitted: List[Tuple[str, Any]] = []
        bool_card.value_changed.connect(lambda k, v: bool_emitted.append((k, v)))

        self.assertFalse(bool_card.checkbox.isChecked())
        self.assertEqual(bool_card.checkbox.text(), "Disabled")
        bool_card.checkbox.click()
        self.assertTrue(bool_card.checkbox.isChecked())
        self.assertEqual(bool_card.checkbox.text(), "Enabled")
        self.assertIs(bool_entry.value, True)
        self.assertEqual(bool_emitted, [("flags/debug", True)])

        bool_card.set_value(False)
        self.assertEqual(len(bool_emitted), 1)
        self.assertEqual(bool_card.checkbox.text(), "Disabled")

        # Str entry
        str_entry = ParamEntry(
            key_path=("frames", "base"),
            dotted_key="frames/base",
            name="base",
            group="frames",
            value="base_link",
            original_value="base_link",
            value_type="str",
        )
        str_card = ParamCard(str_entry)
        str_emitted: List[Tuple[str, Any]] = []
        str_card.value_changed.connect(lambda k, v: str_emitted.append((k, v)))

        self.assertEqual(str_card.str_edit.text(), "base_link")
        str_card.str_edit.setText("odom")
        str_card.str_edit.editingFinished.emit()
        self.assertEqual(str_entry.value, "odom")
        self.assertEqual(str_emitted, [("frames/base", "odom")])

        str_card.set_value("map")
        self.assertEqual(len(str_emitted), 1)
        self.assertEqual(str_card.str_edit.text(), "map")

        # Readonly entry
        ro_entry = ParamEntry(
            key_path=("roi", "bounds"),
            dotted_key="roi/bounds",
            name="bounds",
            group="roi",
            value=[0.0, 1.0],
            original_value=[0.0, 1.0],
            value_type="other",
            readonly=True,
        )
        ro_card = ParamCard(ro_entry)
        self.assertFalse(ro_card.readonly_label.isEnabled())
        self.assertIn("[read-only]", ro_card.readonly_label.text())
        self.assertFalse(ro_card.reset_button.isEnabled())
        self.assertTrue(ro_card.modified_badge.isHidden())

        # Theme sanity checks
        for hex_color in ("#0F172A", "#1E293B", "#334155", "#0B1220", "#3B82F6", "#F1F5F9", "#CBD5E1"):
            self.assertIn(hex_color, DARK_THEME_QSS)
        icon = make_svg_icon('<path d="M3 12a9 9 0 1 0 9-9"/>', "#F1F5F9")
        self.assertFalse(icon.isNull())

    def test_param_card_preserves_high_precision_float_on_set_value_and_reset(self) -> None:
        entry = ParamEntry(
            key_path=("filter", "epsilon"),
            dotted_key="filter/epsilon",
            name="epsilon",
            group="filter",
            value=5e-05,
            original_value=5e-05,
            value_type="float",
            min_val=0.0,
            max_val=0.001,
        )
        card = ParamCard(entry)
        self.assertIsInstance(card.spinbox, QDoubleSpinBox)
        self.assertGreaterEqual(card.spinbox.decimals(), 5)
        self.assertAlmostEqual(card.spinbox.value(), 5e-05, places=10)
        self.assertTrue(card.modified_badge.isHidden())
        self.assertFalse(card.reset_button.isEnabled())

        # Drag slider -> dirty, then Reset -> restores 5e-05 without truncation and clears dirty state.
        card.slider.setValue(500)
        self.assertFalse(card.modified_badge.isHidden())
        self.assertTrue(card.reset_button.isEnabled())

        card.reset_button.click()
        self.assertEqual(entry.value, 5e-05)
        self.assertAlmostEqual(card.spinbox.value(), 5e-05, places=10)
        self.assertTrue(card.modified_badge.isHidden())
        self.assertFalse(card.reset_button.isEnabled())

        # Finer value arriving via set_value updates spinbox decimals (up to 8) and preserves exact value.
        card.set_value(1.234e-05)
        self.assertGreaterEqual(card.spinbox.decimals(), 8)
        self.assertEqual(entry.value, 1.234e-05)
        self.assertAlmostEqual(card.spinbox.value(), 1.234e-05, places=12)

        # Ultra-fine value (>8 decimals) is also preserved on set_value and reset_to_original.
        fine_entry = ParamEntry(
            key_path=("filter", "tiny"),
            dotted_key="filter/tiny",
            name="tiny",
            group="filter",
            value=1e-10,
            original_value=1e-10,
            value_type="float",
            min_val=0.0,
            max_val=1e-6,
        )
        fine_card = ParamCard(fine_entry)
        fine_card.set_value(5e-7)
        self.assertFalse(fine_card.modified_badge.isHidden())
        fine_card.reset_to_original()
        self.assertEqual(fine_entry.value, 1e-10)
        self.assertTrue(fine_card.modified_badge.isHidden())
        self.assertFalse(fine_card.reset_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
