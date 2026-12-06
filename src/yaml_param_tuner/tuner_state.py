"""Pure state machine for universal YAML parameter tuning (UI-toolkit agnostic)."""

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional, Set, Tuple

from yaml_param_tuner.yaml_store import ParamEntry, save_yaml_preserving_comments

STEP_SIZES: Tuple[float, ...] = (0.001, 0.01, 0.1, 1.0)
_STEP_DECIMALS: Dict[float, int] = {0.001: 3, 0.01: 2, 0.1: 1, 1.0: 0}


@dataclass
class DisplayRow:
    """Single visible row in the TUI list (either a group header or a parameter)."""

    kind: str
    group: str
    entry: Optional[ParamEntry] = None


class TunerState:
    """Manages selection, folding, step adjustments, live reload, revert, and YAML save."""

    def __init__(
        self,
        node_ns: str,
        config_path: str,
        entries: List[ParamEntry],
        backend: Any,
    ):
        self.node_ns = node_ns
        self.config_path = config_path
        self.entries = list(entries)
        self.backend = backend
        self.collapsed_groups: Set[str] = set()
        self.selected_index: int = 0
        self.step_index: int = 1  # Default 0.01
        self.connected: bool = True
        self.status_message: str = "Ready"

    def current_step(self) -> float:
        return STEP_SIZES[self.step_index]

    def set_step_index(self, idx: int) -> None:
        if 0 <= idx < len(STEP_SIZES):
            self.step_index = idx
            self.status_message = "Step size: {}".format(self.current_step())

    def visible_rows(self) -> List[DisplayRow]:
        grouped: Dict[str, List[ParamEntry]] = {}
        group_order: List[str] = []
        for entry in self.entries:
            if entry.group not in grouped:
                grouped[entry.group] = []
                group_order.append(entry.group)
            grouped[entry.group].append(entry)

        rows: List[DisplayRow] = []
        for group_name in group_order:
            rows.append(DisplayRow(kind="group", group=group_name, entry=None))
            if group_name not in self.collapsed_groups:
                for entry in grouped[group_name]:
                    rows.append(DisplayRow(kind="param", group=group_name, entry=entry))
        return rows

    def current_row(self) -> Optional[DisplayRow]:
        rows = self.visible_rows()
        if not rows:
            self.selected_index = 0
            return None
        if self.selected_index >= len(rows):
            self.selected_index = len(rows) - 1
        if self.selected_index < 0:
            self.selected_index = 0
        return rows[self.selected_index]

    def move_selection(self, delta: int) -> None:
        rows = self.visible_rows()
        if not rows:
            self.selected_index = 0
            return
        self.selected_index = max(0, min(len(rows) - 1, self.selected_index + delta))

    def _push_updates(self, updates: Dict[str, Any]) -> bool:
        ok, msg = self.backend.set_and_reload(self.node_ns, updates)
        self.connected = ok
        if ok:
            self.status_message = "LIVE / RELOADED ({})".format(msg)
        else:
            self.status_message = "Reload failed: {}".format(msg)
        return ok

    def adjust_current(self, direction: int) -> bool:
        row = self.current_row()
        if row is None or row.kind != "param" or row.entry is None:
            return False
        entry = row.entry
        if entry.readonly:
            self.status_message = "Read-only parameter: {}".format(entry.dotted_key)
            return False

        step_dir = 1 if direction >= 0 else -1
        if entry.value_type == "float":
            step = self.current_step()
            decimals = _STEP_DECIMALS.get(step, 4)
            entry.value = round(float(entry.value) + step_dir * step, decimals)
            return self._push_updates({entry.dotted_key: entry.value})

        if entry.value_type == "int":
            int_step = max(1, int(round(self.current_step())))
            entry.value = int(entry.value) + step_dir * int_step
            return self._push_updates({entry.dotted_key: entry.value})

        if entry.value_type == "bool":
            entry.value = not bool(entry.value)
            return self._push_updates({entry.dotted_key: entry.value})

        self.status_message = "Use Enter to edit string parameter: {}".format(entry.dotted_key)
        return False

    def set_current_from_text(self, text: str) -> bool:
        row = self.current_row()
        if row is None or row.kind != "param" or row.entry is None:
            return False
        entry = row.entry
        if entry.readonly:
            self.status_message = "Read-only parameter: {}".format(entry.dotted_key)
            return False

        raw = text.strip()
        try:
            if entry.value_type == "float":
                parsed = float(raw)
                if not math.isfinite(parsed):
                    raise ValueError("non-finite float")
                new_val: Any = parsed
            elif entry.value_type == "int":
                new_val = int(raw)
            elif entry.value_type == "bool":
                low = raw.lower()
                if low in ("true", "1", "yes", "on"):
                    new_val = True
                elif low in ("false", "0", "no", "off"):
                    new_val = False
                else:
                    raise ValueError("invalid bool")
            elif entry.value_type == "str":
                new_val = text
            else:
                self.status_message = "Read-only parameter: {}".format(entry.dotted_key)
                return False
        except ValueError:
            self.status_message = "Invalid {} value: '{}'".format(entry.value_type, raw)
            return False

        entry.value = new_val
        return self._push_updates({entry.dotted_key: entry.value})

    def toggle_current_or_group(self) -> bool:
        row = self.current_row()
        if row is None:
            return False
        if row.kind == "group":
            if row.group in self.collapsed_groups:
                self.collapsed_groups.remove(row.group)
            else:
                self.collapsed_groups.add(row.group)
            self.current_row()
            return True
        if row.entry is not None and row.entry.value_type == "bool" and not row.entry.readonly:
            row.entry.value = not bool(row.entry.value)
            return self._push_updates({row.entry.dotted_key: row.entry.value})
        return False

    def has_unsaved_changes(self) -> bool:
        return any((not e.readonly) and (e.value != e.original_value) for e in self.entries)

    def revert_to_file(self) -> bool:
        updates: Dict[str, Any] = {}
        for entry in self.entries:
            if not entry.readonly:
                entry.value = entry.original_value
                updates[entry.dotted_key] = entry.original_value
        if not updates:
            self.status_message = "Nothing to revert"
            return True
        ok = self._push_updates(updates)
        if ok:
            self.status_message = "Reverted to YAML values and reloaded"
        return ok

    def save_to_file(self) -> bool:
        try:
            save_yaml_preserving_comments(self.config_path, self.entries)
        except Exception as exc:
            self.status_message = "Save failed: {}".format(exc)
            return False

        for entry in self.entries:
            if not entry.readonly:
                entry.original_value = entry.value
        self.status_message = "Saved to {}".format(self.config_path)
        return True
