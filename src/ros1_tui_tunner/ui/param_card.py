"""Reusable parameter editor card widget for scalar ROS1 parameters."""

from decimal import Decimal, InvalidOperation
import math
from typing import Any, Optional

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QAbstractSpinBox,
    QCheckBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ros1_tui_tunner.ui.theme import ICON_RESET_SVG, TEXT_PRIMARY, make_svg_icon
from ros1_tui_tunner.yaml_store import ParamEntry, default_bounds_for_entry


class ParamCard(QFrame):
    """Compact parameter editor card supporting float, int, bool, str, and readonly entries."""

    value_changed = pyqtSignal(str, object)
    SLIDER_STEPS = 1000

    def __init__(self, entry: ParamEntry, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.entry = entry
        self._syncing = False
        self._min_val = 0.0
        self._max_val = 1.0

        self.min_edit: Optional[QLineEdit] = None
        self.max_edit: Optional[QLineEdit] = None
        self.slider: Optional[QSlider] = None
        self.spinbox: Optional[QAbstractSpinBox] = None
        self.checkbox: Optional[QCheckBox] = None
        self.str_edit: Optional[QLineEdit] = None
        self.readonly_label: Optional[QLabel] = None

        self.setObjectName("ParamCard")
        self.setFrameShape(QFrame.StyledPanel)
        tooltip = (
            "{}\n{}".format(entry.dotted_key, entry.description)
            if entry.description
            else entry.dotted_key
        )
        self.setToolTip(tooltip)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(8)

        # Header row: name, type tag, MODIFIED pill badge, Reset button.
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.setSpacing(8)

        self.name_label = QLabel(entry.name)
        self.name_label.setObjectName("ParamName")
        self.name_label.setToolTip(tooltip)
        header_layout.addWidget(self.name_label)

        self.type_tag = QLabel(entry.value_type)
        self.type_tag.setObjectName("TypeTag")
        header_layout.addWidget(self.type_tag)

        self.modified_badge = QLabel("MODIFIED")
        self.modified_badge.setObjectName("ModifiedBadge")
        header_layout.addWidget(self.modified_badge)

        header_layout.addStretch(1)

        self.reset_button = QPushButton("Reset")
        self.reset_button.setObjectName("ResetButton")
        self.reset_button.setCursor(Qt.PointingHandCursor)
        self.reset_button.setMinimumHeight(28)
        self.reset_button.setIcon(make_svg_icon(ICON_RESET_SVG, TEXT_PRIMARY, 14))
        self.reset_button.setToolTip("Restore original value")
        self.reset_button.clicked.connect(self.reset_to_original)
        header_layout.addWidget(self.reset_button)

        root_layout.addLayout(header_layout)

        self.description_label: Optional[QLabel] = None
        if entry.description:
            self.description_label = QLabel(entry.description)
            self.description_label.setObjectName("DescriptionLabel")
            self.description_label.setWordWrap(True)
            root_layout.addWidget(self.description_label)

        # Editor row by parameter type.
        if entry.readonly or entry.value_type not in ("float", "int", "bool", "str"):
            self._build_readonly_editor(root_layout)
        elif entry.value_type in ("float", "int"):
            self._build_numeric_editor(root_layout)
        elif entry.value_type == "bool":
            self._build_bool_editor(root_layout)
        elif entry.value_type == "str":
            self._build_str_editor(root_layout)

        self.refresh_dirty_state()

    def _build_readonly_editor(self, root_layout: QVBoxLayout) -> None:
        self.readonly_label = QLabel("[read-only] {}".format(self.entry.value))
        self.readonly_label.setObjectName("ReadonlyLabel")
        self.readonly_label.setEnabled(False)
        root_layout.addWidget(self.readonly_label)

    def _build_numeric_editor(self, root_layout: QVBoxLayout) -> None:
        low, high = default_bounds_for_entry(self.entry)
        val = float(self.entry.value)
        if math.isfinite(val):
            if val < low:
                low = val
            if val > high:
                high = val
        if high <= low or not (math.isfinite(low) and math.isfinite(high)):
            low, high = 0.0, 1.0

        self._min_val = float(low)
        self._max_val = float(high)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)

        min_caption = QLabel("Min")
        min_caption.setObjectName("BoundsCaption")
        row.addWidget(min_caption)

        self.min_edit = QLineEdit(self._format_bound(self._min_val))
        self.min_edit.setObjectName("BoundsEdit")
        self.min_edit.setMaximumWidth(76)
        self.min_edit.setMinimumHeight(28)
        self.min_edit.setToolTip("Minimum slider bound")
        self.min_edit.editingFinished.connect(self._on_bounds_edited)
        row.addWidget(self.min_edit)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, self.SLIDER_STEPS)
        self.slider.setCursor(Qt.PointingHandCursor)
        self.slider.setFocusPolicy(Qt.StrongFocus)
        self.slider.setMinimumHeight(28)
        row.addWidget(self.slider, stretch=1)

        max_caption = QLabel("Max")
        max_caption.setObjectName("BoundsCaption")
        row.addWidget(max_caption)

        self.max_edit = QLineEdit(self._format_bound(self._max_val))
        self.max_edit.setObjectName("BoundsEdit")
        self.max_edit.setMaximumWidth(76)
        self.max_edit.setMinimumHeight(28)
        self.max_edit.setToolTip("Maximum slider bound")
        self.max_edit.editingFinished.connect(self._on_bounds_edited)
        row.addWidget(self.max_edit)

        if self.entry.value_type == "float":
            decimals = max(
                self._needed_decimals(self.entry.value),
                self._needed_decimals(self.entry.original_value),
            )
            spin = QDoubleSpinBox()
            spin.setDecimals(decimals)
            spin.setRange(-1e9, 1e9)
            self.spinbox = spin
            spin.setSingleStep(self._compute_float_step())
            spin.setMinimumWidth(104)
            spin.setMinimumHeight(28)
            spin.setValue(float(self.entry.value))
            spin.valueChanged.connect(self._on_spinbox_changed)
        else:
            spin_int = QSpinBox()
            spin_int.setRange(-2000000000, 2000000000)
            spin_int.setSingleStep(1)
            spin_int.setMinimumWidth(96)
            spin_int.setMinimumHeight(28)
            spin_int.setValue(int(self.entry.value))
            spin_int.valueChanged.connect(self._on_spinbox_changed)
            self.spinbox = spin_int

        row.addWidget(self.spinbox)
        root_layout.addLayout(row)

        self._syncing = True
        try:
            self.slider.setValue(self._value_to_slider(self.entry.value))
        finally:
            self._syncing = False
        self.slider.valueChanged.connect(self._on_slider_changed)

    def _build_bool_editor(self, root_layout: QVBoxLayout) -> None:
        checked = bool(self.entry.value)
        self.checkbox = QCheckBox("Enabled" if checked else "Disabled")
        self.checkbox.setCursor(Qt.PointingHandCursor)
        self.checkbox.setMinimumHeight(28)
        self.checkbox.setChecked(checked)
        self.checkbox.toggled.connect(self._on_checkbox_toggled)
        root_layout.addWidget(self.checkbox)

    def _build_str_editor(self, root_layout: QVBoxLayout) -> None:
        self.str_edit = QLineEdit(str(self.entry.value))
        self.str_edit.setObjectName("StrEdit")
        self.str_edit.setMinimumHeight(28)
        self.str_edit.editingFinished.connect(self._on_str_editing_finished)
        root_layout.addWidget(self.str_edit)

    def _needed_decimals(self, value: Any) -> int:
        try:
            val = float(value)
        except (TypeError, ValueError):
            return 4
        if not math.isfinite(val):
            return 4
        try:
            dec = Decimal(str(val)).normalize()
        except InvalidOperation:
            return 4
        exp = dec.as_tuple().exponent
        if isinstance(exp, int) and exp < 0:
            return max(4, min(8, -exp))
        return 4

    def _ensure_spinbox_decimals(self, value: Any) -> None:
        if not isinstance(self.spinbox, QDoubleSpinBox):
            return
        needed = self._needed_decimals(value)
        if needed > self.spinbox.decimals():
            self.spinbox.setDecimals(needed)
            self.spinbox.setSingleStep(self._compute_float_step())

    def _compute_float_step(self) -> float:
        span = self._max_val - self._min_val
        decimals = self.spinbox.decimals() if isinstance(self.spinbox, QDoubleSpinBox) else 4
        min_step = 10.0 ** (-decimals)
        if span <= 0.0 or not math.isfinite(span):
            return max(min_step, 0.01)
        return max(min_step, round(span / 100.0, decimals))

    def _format_bound(self, value: float) -> str:
        if value == 0.0:
            return "0"
        if self.entry.value_type == "int" and float(value).is_integer():
            return str(int(value))
        return "{:.6g}".format(value)

    def _value_to_slider(self, value: Any) -> int:
        span = self._max_val - self._min_val
        if span <= 0.0 or not math.isfinite(span):
            return 0
        ratio = (float(value) - self._min_val) / span
        ratio = max(0.0, min(1.0, ratio))
        return int(round(ratio * self.SLIDER_STEPS))

    def _slider_to_value(self, pos: int) -> Any:
        ratio = float(pos) / float(self.SLIDER_STEPS)
        raw = self._min_val + ratio * (self._max_val - self._min_val)
        if self.entry.value_type == "int":
            return int(round(raw))
        decimals = self.spinbox.decimals() if isinstance(self.spinbox, QDoubleSpinBox) else 4
        val = round(raw, decimals)
        return 0.0 if val == 0.0 else val

    def _expand_bounds_for_value(self, val: float) -> None:
        changed = False
        if val < self._min_val:
            self._min_val = float(val)
            self.entry.min_val = self._min_val
            if self.min_edit is not None:
                self.min_edit.setText(self._format_bound(self._min_val))
            changed = True
        if val > self._max_val:
            self._max_val = float(val)
            self.entry.max_val = self._max_val
            if self.max_edit is not None:
                self.max_edit.setText(self._format_bound(self._max_val))
            changed = True
        if self._max_val <= self._min_val:
            self._max_val = self._min_val + 1.0
            self.entry.max_val = self._max_val
            if self.max_edit is not None:
                self.max_edit.setText(self._format_bound(self._max_val))
            changed = True
        if changed and isinstance(self.spinbox, QDoubleSpinBox):
            self.spinbox.setSingleStep(self._compute_float_step())

    def _on_slider_changed(self, pos: int) -> None:
        if self._syncing or self.spinbox is None:
            return
        prev_val = self.entry.value
        self._syncing = True
        try:
            new_val = self._slider_to_value(pos)
            self.spinbox.setValue(new_val)
            if self.entry.value_type == "int":
                new_val = int(self.spinbox.value())
            else:
                new_val = float(self.spinbox.value())
                if new_val == 0.0:
                    new_val = 0.0
            self.entry.value = new_val
            self.refresh_dirty_state()
        finally:
            self._syncing = False
        if new_val != prev_val:
            self.value_changed.emit(self.entry.dotted_key, new_val)

    def _on_spinbox_changed(self, val: Any) -> None:
        if self._syncing or self.slider is None:
            return
        prev_val = self.entry.value
        self._syncing = True
        try:
            if self.entry.value_type == "int":
                new_val: Any = int(val)
            else:
                new_val = float(val)
                if new_val == 0.0:
                    new_val = 0.0
            self._expand_bounds_for_value(float(new_val))
            self.slider.setValue(self._value_to_slider(new_val))
            self.entry.value = new_val
            self.refresh_dirty_state()
        finally:
            self._syncing = False
        if new_val != prev_val:
            self.value_changed.emit(self.entry.dotted_key, new_val)

    def _on_bounds_edited(self) -> None:
        if self._syncing or self.min_edit is None or self.max_edit is None:
            return
        try:
            low = float(self.min_edit.text().strip())
            high = float(self.max_edit.text().strip())
        except ValueError:
            self.min_edit.setText(self._format_bound(self._min_val))
            self.max_edit.setText(self._format_bound(self._max_val))
            return
        self.set_bounds(low, high)

    def _on_checkbox_toggled(self, checked: bool) -> None:
        if self._syncing or self.checkbox is None:
            return
        self._syncing = True
        try:
            state = bool(checked)
            self.checkbox.setText("Enabled" if state else "Disabled")
            self.entry.value = state
            self.refresh_dirty_state()
        finally:
            self._syncing = False
        self.value_changed.emit(self.entry.dotted_key, state)

    def _on_str_editing_finished(self) -> None:
        if self._syncing or self.str_edit is None:
            return
        new_val = self.str_edit.text()
        if new_val == self.entry.value:
            return
        self.entry.value = new_val
        self.refresh_dirty_state()
        self.value_changed.emit(self.entry.dotted_key, new_val)

    def set_bounds(self, min_val: float, max_val: float) -> None:
        """Update slider [min, max] bounds, rejecting non-finite or inverted bounds safely."""
        if self.slider is None or self.min_edit is None or self.max_edit is None:
            return
        try:
            low = float(min_val)
            high = float(max_val)
        except (TypeError, ValueError):
            self.min_edit.setText(self._format_bound(self._min_val))
            self.max_edit.setText(self._format_bound(self._max_val))
            return

        if not (math.isfinite(low) and math.isfinite(high) and low < high):
            self.min_edit.setText(self._format_bound(self._min_val))
            self.max_edit.setText(self._format_bound(self._max_val))
            return

        self._min_val = low
        self._max_val = high
        self.entry.min_val = low
        self.entry.max_val = high
        self.min_edit.setText(self._format_bound(low))
        self.max_edit.setText(self._format_bound(high))
        if isinstance(self.spinbox, QDoubleSpinBox):
            self.spinbox.setSingleStep(self._compute_float_step())

        self._syncing = True
        try:
            self.slider.setValue(self._value_to_slider(self.entry.value))
        finally:
            self._syncing = False

    def set_value(self, value: Any) -> None:
        """Programmatically set widget and entry value without emitting value_changed."""
        self._syncing = True
        try:
            if self.entry.readonly or self.readonly_label is not None:
                self.entry.value = value
                if self.readonly_label is not None:
                    self.readonly_label.setText("[read-only] {}".format(value))
            elif self.entry.value_type == "float" and self.spinbox is not None and self.slider is not None:
                val = float(value)
                if not math.isfinite(val):
                    return
                if val == 0.0:
                    val = 0.0
                self._expand_bounds_for_value(val)
                self._ensure_spinbox_decimals(val)
                self.spinbox.setValue(val)
                self.entry.value = val
                self.slider.setValue(self._value_to_slider(val))
            elif self.entry.value_type == "int" and self.spinbox is not None and self.slider is not None:
                int_val = int(value)
                self._expand_bounds_for_value(float(int_val))
                self.spinbox.setValue(int_val)
                self.entry.value = int(self.spinbox.value())
                self.slider.setValue(self._value_to_slider(self.entry.value))
            elif self.entry.value_type == "bool" and self.checkbox is not None:
                checked = bool(value)
                self.entry.value = checked
                self.checkbox.setChecked(checked)
                self.checkbox.setText("Enabled" if checked else "Disabled")
            elif self.entry.value_type == "str" and self.str_edit is not None:
                text = str(value)
                self.entry.value = text
                self.str_edit.setText(text)
        finally:
            self._syncing = False
        self.refresh_dirty_state()

    def refresh_dirty_state(self) -> None:
        """Update MODIFIED badge, Reset button enabled state, and QSS dirty property."""
        dirty = (not self.entry.readonly) and (self.entry.value != self.entry.original_value)
        self.modified_badge.setVisible(dirty)
        self.reset_button.setEnabled(dirty)
        desired = "true" if dirty else "false"
        if self.property("dirty") != desired:
            self.setProperty("dirty", desired)
            style = self.style()
            if style is not None:
                style.unpolish(self)
                style.polish(self)

    def reset_to_original(self) -> None:
        """Restore entry.original_value and emit value_changed if modified."""
        if self.entry.readonly:
            return
        changed = self.entry.value != self.entry.original_value
        self.set_value(self.entry.original_value)
        if changed:
            self.value_changed.emit(self.entry.dotted_key, self.entry.value)
