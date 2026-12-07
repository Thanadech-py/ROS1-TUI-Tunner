"""Curses Terminal UI for universal ROS1 YAML parameter tuning."""

import argparse
import curses
import os
import sys
from typing import Any, Callable, List, Optional, Sequence

from ros1_tui_tunner.ros_backend import NodeTarget, ParamBackend
from ros1_tui_tunner.tuner_state import DisplayRow, STEP_SIZES, TunerState
from ros1_tui_tunner.yaml_store import format_yaml_scalar, load_yaml_entries


def parse_cli_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Parse CLI arguments for the tuner entrypoint."""
    parser = argparse.ArgumentParser(description="Universal ROS1 parameter tuner (TUI / PyQt5 GUI).")
    parser.add_argument("--node", default=None, help="Target node namespace (e.g. /earthblock_detection)")
    parser.add_argument("--config", default=None, help="Path to target YAML config file")
    ui_group = parser.add_mutually_exclusive_group()
    ui_group.add_argument(
        "--ui",
        choices=("ask", "tui", "gui"),
        default="ask",
        help="UI mode selector ('ask', 'tui', or 'gui'; default: ask)",
    )
    ui_group.add_argument(
        "--tui",
        action="store_const",
        const="tui",
        dest="ui",
        help="Launch directly in curses terminal UI mode",
    )
    ui_group.add_argument(
        "--gui",
        action="store_const",
        const="gui",
        dest="ui",
        help="Launch directly in PyQt5 desktop GUI mode",
    )
    return parser.parse_args(argv)


def resolve_ui_mode(
    requested_mode: str,
    has_display: bool,
    is_ssh: bool,
    pyqt_available: bool,
    input_fn: Callable[[str], str] = input,
) -> str:
    """Resolve 'tui' vs 'gui' before importing PyQt5, with safe SSH/headless fallback."""
    mode = (requested_mode or "ask").strip().lower()
    can_gui = bool(has_display and pyqt_available)

    if mode == "tui":
        return "tui"

    if mode == "gui":
        if can_gui:
            return "gui"
        reason = "PyQt5 not installed" if not pyqt_available else "no DISPLAY available"
        sys.stderr.write("GUI requested ({}) — falling back to TUI.\n".format(reason))
        return "tui"

    default_mode = "gui" if (can_gui and not is_ssh) else "tui"
    default_num = "2" if default_mode == "gui" else "1"
    tui_tag = " [default]" if default_mode == "tui" else ""
    gui_tag = " [default]" if default_mode == "gui" else ""
    if not pyqt_available:
        gui_note = " (unavailable: PyQt5 missing)"
    elif not has_display:
        gui_note = " (unavailable: no DISPLAY)"
    else:
        gui_note = ""

    print("Select UI mode:")
    print("  [1] TUI (Terminal / SSH){}".format(tui_tag))
    print("  [2] GUI (PyQt5 Desktop){}{}".format(gui_note, gui_tag))

    try:
        choice = input_fn("Choice [1/2] (Enter = {}): ".format(default_num)).strip().lower()
    except EOFError:
        return default_mode

    if not choice:
        return default_mode
    if choice in ("1", "t", "tui"):
        return "tui"
    if choice in ("2", "g", "gui"):
        if can_gui:
            return "gui"
        reason = "PyQt5 not installed" if not pyqt_available else "no DISPLAY available"
        sys.stderr.write("GUI unavailable ({}) — falling back to TUI.\n".format(reason))
        return "tui"
    return default_mode


def filter_tui_targets(targets: Sequence[NodeTarget]) -> List[NodeTarget]:
    """Keep only ~reload_params targets supported by the curses YAML TUI."""
    return [target for target in targets if getattr(target, "mode", "reload_params") == "reload_params"]


def _coerce_live_value(raw_val: Any, value_type: str) -> Any:
    if value_type == "bool":
        return bool(raw_val)
    if value_type == "int":
        return int(raw_val)
    if value_type == "float":
        return float(raw_val)
    if value_type == "str":
        return str(raw_val)
    return raw_val


def build_state_from_config(node_ns: str, config_path: str, backend: ParamBackend) -> TunerState:
    """Load YAML entries and sync live ROS Parameter Server values into a TunerState."""
    entries = load_yaml_entries(config_path)
    live = backend.fetch_live_values(node_ns, entries)
    for entry in entries:
        if entry.readonly or entry.dotted_key not in live:
            continue
        try:
            entry.value = _coerce_live_value(live[entry.dotted_key], entry.value_type)
        except (TypeError, ValueError):
            pass
    return TunerState(node_ns=node_ns, config_path=config_path, entries=entries, backend=backend)


def format_display_row(row: DisplayRow, collapsed: bool, width: int) -> str:
    """Format a group header or parameter entry into a single fixed-width display line."""
    if row.kind == "group":
        marker = ">" if collapsed else "v"
        return " {} {}/".format(marker, row.group)[: max(1, width)]

    entry = row.entry
    if entry is None:
        return ""
    if entry.value_type == "bool":
        val_text = "true" if entry.value else "false"
    elif entry.value_type == "float":
        val_text = format_yaml_scalar(entry.value, "float")
    else:
        val_text = str(entry.value)

    dirty_mark = "*" if (not entry.readonly and entry.value != entry.original_value) else " "
    ro_tag = " [ro]" if entry.readonly else ""
    line = "   {} {:<28} : {:<14} ({}){}".format(
        dirty_mark, entry.name[:28], val_text[:14], entry.value_type, ro_tag
    )
    return line[: max(1, width)]


def compute_scroll_offset(selected: int, current_offset: int, viewport_height: int) -> int:
    """Keep the selected row inside the visible viewport."""
    if viewport_height <= 0:
        return 0
    if selected < current_offset:
        return selected
    if selected >= current_offset + viewport_height:
        return selected - viewport_height + 1
    return current_offset


def _safe_addnstr(win: Any, y: int, x: int, text: str, attr: int = 0) -> None:
    max_y, max_x = win.getmaxyx()
    if y < 0 or y >= max_y or x < 0 or x >= max_x:
        return
    limit = max_x - x - 1
    if limit <= 0:
        return
    try:
        win.addnstr(y, x, text, limit, attr)
    except curses.error:
        pass


def _prompt_line(stdscr: Any, prompt: str, initial: str = "") -> Optional[str]:
    max_y, max_x = stdscr.getmaxyx()
    y = max(0, max_y - 1)
    stdscr.move(y, 0)
    stdscr.clrtoeol()
    _safe_addnstr(stdscr, y, 0, prompt)
    stdscr.refresh()

    curses.echo()
    curses.curs_set(1)
    buf = list(initial)
    try:
        while True:
            stdscr.move(y, 0)
            stdscr.clrtoeol()
            shown = prompt + "".join(buf)
            _safe_addnstr(stdscr, y, 0, shown)
            cursor_x = min(max_x - 1, len(shown))
            stdscr.move(y, cursor_x)
            stdscr.refresh()

            ch = stdscr.getch()
            if ch in (10, 13, curses.KEY_ENTER):
                return "".join(buf)
            if ch == 27:  # Esc
                return None
            if ch in (curses.KEY_BACKSPACE, 127, 8):
                if buf:
                    buf.pop()
                continue
            if 32 <= ch <= 126:
                buf.append(chr(ch))
    finally:
        curses.noecho()
        curses.curs_set(0)


def pick_node_dialog(stdscr: Any, backend: ParamBackend) -> Optional[NodeTarget]:
    """Interactive curses picker for nodes advertising */reload_params."""
    nodes = filter_tui_targets(backend.discover_tunable_nodes())
    idx = 0
    while True:
        stdscr.erase()
        max_y, max_x = stdscr.getmaxyx()
        _safe_addnstr(stdscr, 0, 0, "Select ROS Node (~reload_params)", curses.A_BOLD)
        _safe_addnstr(
            stdscr,
            1,
            0,
            "[Up/Down] Select  [Enter] Open  [R] Refresh  [Esc/Q] Cancel",
        )
        if not nodes:
            _safe_addnstr(stdscr, 3, 2, "No nodes advertising */reload_params (std_srvs/Trigger) found.")
        else:
            for row_i, node in enumerate(nodes):
                y = 3 + row_i
                if y >= max_y - 1:
                    break
                cfg_label = node.config_file if node.config_file else "(manual .yaml path)"
                line = " > {}   [{}]".format(node.namespace, cfg_label)
                attr = curses.A_REVERSE if row_i == idx else 0
                _safe_addnstr(stdscr, y, 0, line, attr)

        stdscr.refresh()
        key = stdscr.getch()
        if key in (27, ord("q"), ord("Q")):
            return None
        if key in (ord("r"), ord("R")):
            nodes = filter_tui_targets(backend.discover_tunable_nodes())
            idx = 0
            continue
        if key == curses.KEY_UP and nodes:
            idx = max(0, idx - 1)
        elif key == curses.KEY_DOWN and nodes:
            idx = min(len(nodes) - 1, idx + 1)
        elif key in (10, 13, curses.KEY_ENTER) and nodes:
            chosen = nodes[idx]
            if chosen.config_file and os.path.isfile(chosen.config_file):
                return chosen
            typed = _prompt_line(stdscr, "YAML path for {}: ".format(chosen.namespace))
            if typed:
                expanded = os.path.expanduser(typed.strip())
                if os.path.isfile(expanded):
                    return NodeTarget(chosen.namespace, chosen.service_name, expanded)
                _safe_addnstr(stdscr, max(0, max_y - 1), 0, "File not found: {}".format(expanded))
                stdscr.getch()


def _init_colors() -> None:
    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_GREEN, -1)
    curses.init_pair(3, curses.COLOR_YELLOW, -1)
    curses.init_pair(4, curses.COLOR_RED, -1)


def _render_tuner(stdscr: Any, state: TunerState, scroll_offset: int) -> int:
    stdscr.erase()
    max_y, max_x = stdscr.getmaxyx()

    conn_tag = "[LIVE]" if state.connected else "[ERROR]"
    mod_tag = " [MODIFIED]" if state.has_unsaved_changes() else ""
    header = "YAML Param Tuner | Node: {} {} {}".format(state.node_ns, conn_tag, mod_tag)
    file_line = "File: {}".format(state.config_path)

    header_attr = curses.A_BOLD | (curses.color_pair(2) if state.connected else curses.color_pair(4))
    _safe_addnstr(stdscr, 0, 0, header, header_attr)
    _safe_addnstr(stdscr, 1, 0, file_line)
    _safe_addnstr(stdscr, 2, 0, "-" * max(1, max_x - 1))

    footer_lines = 4
    body_top = 3
    viewport_h = max(1, max_y - body_top - footer_lines)
    rows = state.visible_rows()
    state.current_row()
    scroll_offset = compute_scroll_offset(state.selected_index, scroll_offset, viewport_h)

    for view_i in range(viewport_h):
        row_idx = scroll_offset + view_i
        if row_idx >= len(rows):
            break
        row = rows[row_idx]
        text = format_display_row(row, row.group in state.collapsed_groups, max_x - 1)
        attr = 0
        if row.kind == "group":
            attr |= curses.A_BOLD | curses.color_pair(1)
        elif row.entry is not None and not row.entry.readonly and row.entry.value != row.entry.original_value:
            attr |= curses.color_pair(3)
        if row_idx == state.selected_index:
            attr |= curses.A_REVERSE
        _safe_addnstr(stdscr, body_top + view_i, 0, text, attr)

    footer_y = body_top + viewport_h
    _safe_addnstr(stdscr, footer_y, 0, "-" * max(1, max_x - 1))
    step_labels = " | ".join(
        "[{}] {}".format(i + 1, s) if i == state.step_index else "{}:{}".format(i + 1, s)
        for i, s in enumerate(STEP_SIZES)
    )
    _safe_addnstr(stdscr, footer_y + 1, 0, "Step: {}".format(step_labels))
    _safe_addnstr(
        stdscr,
        footer_y + 2,
        0,
        "[Up/Dn] Select  [Lt/Rt] -/+  [Enter] Edit  [Space] Fold/Toggle  [R] Revert  [S] Save  [N] Node  [Q] Quit",
    )
    status_attr = curses.color_pair(2) if state.connected else curses.color_pair(4)
    _safe_addnstr(stdscr, footer_y + 3, 0, "Status: {}".format(state.status_message), status_attr)
    stdscr.refresh()
    return scroll_offset


def run_tui(stdscr: Any, initial_state: Optional[TunerState], backend: ParamBackend) -> None:
    """Main curses event loop."""
    curses.curs_set(0)
    stdscr.keypad(True)
    _init_colors()

    state = initial_state
    if state is None:
        chosen = pick_node_dialog(stdscr, backend)
        if chosen is None or chosen.config_file is None:
            return
        state = build_state_from_config(chosen.namespace, chosen.config_file, backend)

    scroll_offset = 0
    while True:
        scroll_offset = _render_tuner(stdscr, state, scroll_offset)
        key = stdscr.getch()

        if key == curses.KEY_RESIZE:
            continue
        if key == curses.KEY_UP:
            state.move_selection(-1)
        elif key == curses.KEY_DOWN:
            state.move_selection(+1)
        elif key == curses.KEY_LEFT:
            state.adjust_current(-1)
        elif key == curses.KEY_RIGHT:
            state.adjust_current(+1)
        elif key == ord(" "):
            state.toggle_current_or_group()
        elif key in (ord("1"), ord("2"), ord("3"), ord("4")):
            state.set_step_index(int(chr(key)) - 1)
        elif key in (10, 13, curses.KEY_ENTER):
            row = state.current_row()
            if row is not None and row.kind == "group":
                state.toggle_current_or_group()
            elif row is not None and row.entry is not None and not row.entry.readonly:
                typed = _prompt_line(stdscr, "New value for {}: ".format(row.entry.dotted_key))
                if typed is not None:
                    state.set_current_from_text(typed)
        elif key in (ord("r"), ord("R")):
            state.revert_to_file()
        elif key in (ord("s"), ord("S")):
            state.save_to_file()
        elif key in (ord("n"), ord("N")):
            chosen = pick_node_dialog(stdscr, backend)
            if chosen is not None and chosen.config_file is not None:
                try:
                    state = build_state_from_config(chosen.namespace, chosen.config_file, backend)
                    scroll_offset = 0
                except Exception as exc:
                    state.status_message = "Load failed: {}".format(exc)
        elif key in (ord("q"), ord("Q")):
            if not state.has_unsaved_changes():
                return
            ans = _prompt_line(stdscr, "Unsaved changes! Save before quit? [y/n/c]: ")
            if ans is None:
                continue
            low = ans.strip().lower()
            if low in ("y", "yes"):
                if state.save_to_file():
                    return
            elif low in ("n", "no"):
                return
