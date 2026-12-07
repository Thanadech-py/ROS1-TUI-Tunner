"""Compact 2-column PyQt5 MainWindow for side-by-side RViz parameter tuning."""

import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional, Tuple

import yaml
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QCloseEvent, QKeySequence
from PyQt5.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QShortcut,
    QSizePolicy,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ros1_tui_tunner.ros_backend import NodeTarget, ParamBackend
from ros1_tui_tunner.tuner_state import TunerState
from ros1_tui_tunner.ui.param_card import ParamCard
from ros1_tui_tunner.ui.theme import (
    ICON_FOLDER_SVG,
    ICON_REFRESH_SVG,
    ICON_RESET_SVG,
    ICON_SAVE_SVG,
    TEXT_PRIMARY,
    make_svg_icon,
)
from ros1_tui_tunner.yaml_store import ParamEntry, load_yaml_entries, save_yaml_preserving_comments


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


def _entries_to_nested_dict(entries: List[ParamEntry]) -> Dict[str, Any]:
    root: Dict[str, Any] = {}
    for entry in entries:
        cursor = root
        for part in entry.key_path[:-1]:
            if part not in cursor or not isinstance(cursor[part], dict):
                cursor[part] = {}
            cursor = cursor[part]
        cursor[entry.key_path[-1]] = entry.value
    return root


def _write_yaml_atomically(dest_path: str, data: Dict[str, Any]) -> None:
    parent_dir = os.path.dirname(os.path.abspath(dest_path)) or "."
    fd, tmp_path = tempfile.mkstemp(prefix=".yaml_tuner_", suffix=".tmp", dir=parent_dir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as tmp_handle:
            yaml.safe_dump(data, tmp_handle, sort_keys=False, default_flow_style=False)
        os.replace(tmp_path, dest_path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


class MainWindow(QMainWindow):
    """Compact 2-column ROS1 parameter tuning window designed to sit beside RViz."""

    DEBOUNCE_MS = 50

    def __init__(
        self,
        backend: ParamBackend,
        initial_state: Optional[TunerState] = None,
        initial_mode: str = "reload_params",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self._backend = backend
        self._state: Optional[TunerState] = None
        self._current_mode: str = initial_mode
        self._pending_updates: Dict[str, Any] = {}
        self._discovered_nodes: List[NodeTarget] = []

        self.cards_by_key: Dict[str, ParamCard] = {}
        self.group_sections: Dict[str, QWidget] = {}
        self.group_headers: Dict[str, QToolButton] = {}
        self.group_bodies: Dict[str, QWidget] = {}
        self._group_cards: Dict[str, List[ParamCard]] = {}
        self.active_group: Optional[str] = None

        self._debounce_timer = QTimer(self)
        self._debounce_timer.setSingleShot(True)
        self._debounce_timer.setInterval(self.DEBOUNCE_MS)
        self._debounce_timer.timeout.connect(self._flush_pending_updates)

        self.resize(820, 680)
        self.setMinimumSize(640, 480)
        self._build_ui()
        self._bind_shortcuts()

        self.refresh_nodes(select_current=False)
        if initial_state is not None:
            self.set_state(initial_state, mode=initial_mode)
        else:
            self._render_empty_workspace()

    def _build_ui(self) -> None:
        central = QWidget(self)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(10, 10, 10, 10)
        root_layout.setSpacing(8)

        splitter = QSplitter(Qt.Horizontal, central)
        splitter.setChildrenCollapsible(False)

        sidebar = self._build_sidebar()
        workspace = self._build_workspace()

        splitter.addWidget(sidebar)
        splitter.addWidget(workspace)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([256, 544])

        root_layout.addWidget(splitter)
        self.setCentralWidget(central)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("SidebarPanel")
        sidebar.setMinimumWidth(240)
        sidebar.setMaximumWidth(280)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Section 1: ROS Nodes
        nodes_header = QHBoxLayout()
        nodes_header.setContentsMargins(0, 0, 0, 0)
        nodes_header.setSpacing(6)
        nodes_title = QLabel("ROS NODES")
        nodes_title.setObjectName("SectionTitle")
        nodes_header.addWidget(nodes_title)
        nodes_header.addStretch(1)

        self.refresh_nodes_button = QPushButton("Refresh")
        self.refresh_nodes_button.setCursor(Qt.PointingHandCursor)
        self.refresh_nodes_button.setMinimumHeight(28)
        self.refresh_nodes_button.setIcon(make_svg_icon(ICON_REFRESH_SVG, TEXT_PRIMARY, 14))
        self.refresh_nodes_button.setToolTip("Discover ~reload_params and dynamic_reconfigure nodes (F5)")
        self.refresh_nodes_button.clicked.connect(lambda: self.refresh_nodes(select_current=True))
        nodes_header.addWidget(self.refresh_nodes_button)
        layout.addLayout(nodes_header)

        self.nodes_list = QListWidget()
        self.nodes_list.setMinimumHeight(90)
        self.nodes_list.setMaximumHeight(140)
        self.nodes_list.setCursor(Qt.PointingHandCursor)
        self.nodes_list.itemClicked.connect(self._on_node_item_clicked)
        self.nodes_list.itemActivated.connect(self._on_node_item_clicked)
        layout.addWidget(self.nodes_list)

        # Section 2: Config File
        cfg_title = QLabel("CONFIG FILE")
        cfg_title.setObjectName("SectionTitle")
        layout.addWidget(cfg_title)

        self.config_path_label = QLabel("(no YAML loaded)")
        self.config_path_label.setObjectName("PathLabel")
        self.config_path_label.setMinimumHeight(28)
        layout.addWidget(self.config_path_label)

        self.open_yaml_button = QPushButton("Open YAML...")
        self.open_yaml_button.setCursor(Qt.PointingHandCursor)
        self.open_yaml_button.setMinimumHeight(28)
        self.open_yaml_button.setIcon(make_svg_icon(ICON_FOLDER_SVG, TEXT_PRIMARY, 14))
        self.open_yaml_button.setToolTip("Load parameters from a YAML file (Ctrl+O)")
        self.open_yaml_button.clicked.connect(self._on_open_yaml_clicked)
        layout.addWidget(self.open_yaml_button)

        # Section 3: Groups
        groups_title = QLabel("GROUPS")
        groups_title.setObjectName("SectionTitle")
        layout.addWidget(groups_title)

        self.groups_list = QListWidget()
        self.groups_list.setCursor(Qt.PointingHandCursor)
        self.groups_list.itemClicked.connect(self._on_group_item_clicked)
        self.groups_list.itemActivated.connect(self._on_group_item_clicked)
        layout.addWidget(self.groups_list, stretch=1)

        # Sticky bottom actions
        actions_layout = QVBoxLayout()
        actions_layout.setContentsMargins(0, 4, 0, 0)
        actions_layout.setSpacing(6)

        self.save_button = QPushButton("Save YAML")
        self.save_button.setObjectName("PrimaryButton")
        self.save_button.setCursor(Qt.PointingHandCursor)
        self.save_button.setMinimumHeight(32)
        self.save_button.setIcon(make_svg_icon(ICON_SAVE_SVG, TEXT_PRIMARY, 14))
        self.save_button.setToolTip("Save YAML preserving comments (Ctrl+S)")
        self.save_button.clicked.connect(self.save_yaml)
        actions_layout.addWidget(self.save_button)

        secondary_row = QHBoxLayout()
        secondary_row.setContentsMargins(0, 0, 0, 0)
        secondary_row.setSpacing(6)

        self.save_as_button = QPushButton("Save As...")
        self.save_as_button.setCursor(Qt.PointingHandCursor)
        self.save_as_button.setMinimumHeight(28)
        self.save_as_button.clicked.connect(lambda: self.save_yaml_as())
        secondary_row.addWidget(self.save_as_button)

        self.revert_button = QPushButton("Revert All")
        self.revert_button.setCursor(Qt.PointingHandCursor)
        self.revert_button.setMinimumHeight(28)
        self.revert_button.setIcon(make_svg_icon(ICON_RESET_SVG, TEXT_PRIMARY, 14))
        self.revert_button.setToolTip("Restore all parameters to saved values and push to ROS")
        self.revert_button.clicked.connect(self.revert_all)
        secondary_row.addWidget(self.revert_button)

        actions_layout.addLayout(secondary_row)
        layout.addLayout(actions_layout)
        return sidebar

    def _build_workspace(self) -> QWidget:
        workspace = QWidget()
        layout = QVBoxLayout(workspace)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        toolbar = QFrame()
        toolbar.setObjectName("ToolbarPanel")
        toolbar_layout = QVBoxLayout(toolbar)
        toolbar_layout.setContentsMargins(10, 8, 10, 8)
        toolbar_layout.setSpacing(6)

        # Row 1: Search + Expand / Collapse All
        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(6)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter parameters...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setMinimumHeight(28)
        self.search_input.setToolTip("Filter parameters by name, key, group, or description (Ctrl+F)")
        self.search_input.textChanged.connect(self._apply_filter)
        top_row.addWidget(self.search_input, stretch=1)

        self.expand_all_button = QPushButton("Expand All")
        self.expand_all_button.setCursor(Qt.PointingHandCursor)
        self.expand_all_button.setMinimumHeight(28)
        self.expand_all_button.clicked.connect(self.expand_all_groups)
        top_row.addWidget(self.expand_all_button)

        self.collapse_all_button = QPushButton("Collapse All")
        self.collapse_all_button.setCursor(Qt.PointingHandCursor)
        self.collapse_all_button.setMinimumHeight(28)
        self.collapse_all_button.clicked.connect(self.collapse_all_groups)
        top_row.addWidget(self.collapse_all_button)
        toolbar_layout.addLayout(top_row)

        # Row 2: Status pill + status message + modified count badge
        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(8)

        self.status_pill = QLabel("IDLE")
        self.status_pill.setObjectName("StatusPill")
        self.status_pill.setProperty("state", "idle")
        status_row.addWidget(self.status_pill)

        self.status_message_label = QLabel("Ready")
        self.status_message_label.setObjectName("StatusMessage")
        self.status_message_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        status_row.addWidget(self.status_message_label, stretch=1)

        self.modified_count_badge = QLabel("0 modified")
        self.modified_count_badge.setObjectName("ModifiedBadge")
        self.modified_count_badge.setVisible(False)
        status_row.addWidget(self.modified_count_badge)

        toolbar_layout.addLayout(status_row)
        layout.addWidget(toolbar)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.workspace_container = QWidget()
        self.workspace_layout = QVBoxLayout(self.workspace_container)
        self.workspace_layout.setContentsMargins(2, 2, 2, 2)
        self.workspace_layout.setSpacing(10)
        self.scroll_area.setWidget(self.workspace_container)
        layout.addWidget(self.scroll_area, stretch=1)

        return workspace

    def _bind_shortcuts(self) -> None:
        self._shortcut_find = QShortcut(QKeySequence("Ctrl+F"), self)
        self._shortcut_find.setContext(Qt.WidgetWithChildrenShortcut)
        self._shortcut_find.activated.connect(self._focus_search)

        self._shortcut_save = QShortcut(QKeySequence("Ctrl+S"), self)
        self._shortcut_save.setContext(Qt.WidgetWithChildrenShortcut)
        self._shortcut_save.activated.connect(self.save_yaml)

        self._shortcut_open = QShortcut(QKeySequence("Ctrl+O"), self)
        self._shortcut_open.setContext(Qt.WidgetWithChildrenShortcut)
        self._shortcut_open.activated.connect(self._on_open_yaml_clicked)

        self._shortcut_refresh = QShortcut(QKeySequence("F5"), self)
        self._shortcut_refresh.setContext(Qt.WidgetWithChildrenShortcut)
        self._shortcut_refresh.activated.connect(lambda: self.refresh_nodes(select_current=True))

    def _focus_search(self) -> None:
        self.search_input.setFocus(Qt.ShortcutFocusReason)
        self.search_input.selectAll()

    def _set_status(self, state_name: str, pill_text: str, message: str) -> None:
        self.status_pill.setText(pill_text)
        if self.status_pill.property("state") != state_name:
            self.status_pill.setProperty("state", state_name)
            style = self.status_pill.style()
            if style is not None:
                style.unpolish(self.status_pill)
                style.polish(self.status_pill)
        self.status_message_label.setText(message)
        self.status_message_label.setToolTip(message)

    def show_error_status(self, message: str) -> None:
        """Display an error status pill and message banner in the workspace toolbar."""
        self._set_status("error", "ERROR", message)

    def _clear_workspace(self) -> None:
        self.cards_by_key.clear()
        self.group_sections.clear()
        self.group_headers.clear()
        self.group_bodies.clear()
        self._group_cards.clear()
        self.groups_list.clear()
        self.active_group = None

        while self.workspace_layout.count():
            item = self.workspace_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _render_empty_workspace(self) -> None:
        self._clear_workspace()
        empty = QLabel("Select a ROS node from the sidebar or click Open YAML... to begin tuning.")
        empty.setObjectName("EmptyState")
        empty.setWordWrap(True)
        empty.setAlignment(Qt.AlignCenter)
        self.workspace_layout.addWidget(empty)
        self.workspace_layout.addStretch(1)
        self._set_status("idle", "IDLE", "No node or YAML config loaded")
        self._update_config_path_label("")
        self._refresh_dirty_summary()

    def _update_config_path_label(self, config_path: str) -> None:
        clean = (config_path or "").strip()
        if not clean:
            label = "(no YAML — dynamic_reconfigure)" if self._current_mode == "dynamic_reconfigure" else "(no YAML loaded)"
            self.config_path_label.setText(label)
            self.config_path_label.setToolTip("No YAML file associated with the active state")
            return
        self.config_path_label.setText(os.path.basename(clean) or clean)
        self.config_path_label.setToolTip(clean)

    def set_state(self, state: TunerState, mode: str = "reload_params") -> None:
        """Bind a TunerState and rebuild the grouped parameter cards."""
        self._debounce_timer.stop()
        self._pending_updates.clear()
        self._state = state
        self._current_mode = mode
        self._clear_workspace()

        grouped: Dict[str, List[ParamEntry]] = {}
        group_order: List[str] = []
        for entry in state.entries:
            if entry.group not in grouped:
                grouped[entry.group] = []
                group_order.append(entry.group)
            grouped[entry.group].append(entry)

        if not group_order:
            empty = QLabel("No tunable scalar parameters found.")
            empty.setObjectName("EmptyState")
            empty.setAlignment(Qt.AlignCenter)
            self.workspace_layout.addWidget(empty)
        else:
            for group_name in group_order:
                group_entries = grouped[group_name]
                self._add_group_section(group_name, group_entries)
                item = QListWidgetItem("{} ({})".format(group_name, len(group_entries)))
                item.setData(Qt.UserRole, group_name)
                self.groups_list.addItem(item)

        self.workspace_layout.addStretch(1)
        self._update_config_path_label(state.config_path)
        self._highlight_matching_node()

        if state.connected:
            self._set_status("live", "LIVE", state.status_message or "Connected to {}".format(state.node_ns))
        else:
            self._set_status("error", "ERROR", state.status_message or "Disconnected")

        self._refresh_dirty_summary()
        if self.search_input.text().strip():
            self._apply_filter(self.search_input.text())

    def _add_group_section(self, group_name: str, group_entries: List[ParamEntry]) -> None:
        section = QFrame()
        section.setObjectName("GroupSection")
        section_layout = QVBoxLayout(section)
        section_layout.setContentsMargins(0, 0, 0, 0)
        section_layout.setSpacing(6)

        expanded = self._state is None or group_name not in self._state.collapsed_groups
        header_btn = QToolButton()
        header_btn.setObjectName("GroupHeader")
        header_btn.setCheckable(True)
        header_btn.setChecked(expanded)
        header_btn.setCursor(Qt.PointingHandCursor)
        header_btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        header_btn.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        header_btn.setText("{} ({})".format(group_name, len(group_entries)))
        header_btn.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        section_layout.addWidget(header_btn)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(0, 2, 0, 4)
        body_layout.setSpacing(8)
        body.setVisible(expanded)

        cards: List[ParamCard] = []
        for entry in group_entries:
            card = ParamCard(entry)
            card.value_changed.connect(self._on_card_value_changed)
            body_layout.addWidget(card)
            self.cards_by_key[entry.dotted_key] = card
            cards.append(card)

        section_layout.addWidget(body)
        self.workspace_layout.addWidget(section)

        header_btn.toggled.connect(
            lambda checked, g=group_name: self._on_group_toggled(g, checked)
        )

        self.group_sections[group_name] = section
        self.group_headers[group_name] = header_btn
        self.group_bodies[group_name] = body
        self._group_cards[group_name] = cards

    def _on_group_toggled(self, group_name: str, expanded: bool) -> None:
        if self._state is not None:
            if expanded:
                self._state.collapsed_groups.discard(group_name)
            else:
                self._state.collapsed_groups.add(group_name)
        header = self.group_headers.get(group_name)
        body = self.group_bodies.get(group_name)
        if header is not None:
            header.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
        if body is not None:
            body.setVisible(expanded)

    def set_group_expanded(self, group_name: str, expanded: bool) -> None:
        """Expand or collapse a single parameter group section."""
        header = self.group_headers.get(group_name)
        if header is None:
            return
        header.blockSignals(True)
        header.setChecked(expanded)
        header.blockSignals(False)
        self._on_group_toggled(group_name, expanded)

    def expand_all_groups(self) -> None:
        """Expand all parameter group sections."""
        for group_name in list(self.group_headers):
            self.set_group_expanded(group_name, True)

    def collapse_all_groups(self) -> None:
        """Collapse all parameter group sections."""
        for group_name in list(self.group_headers):
            self.set_group_expanded(group_name, False)

    def _apply_filter(self, text: str) -> None:
        query = text.strip().lower()
        for group_name, cards in self._group_cards.items():
            visible_count = 0
            for card in cards:
                entry = card.entry
                matched = (
                    not query
                    or query in entry.name.lower()
                    or query in entry.dotted_key.lower()
                    or query in entry.description.lower()
                    or query in entry.group.lower()
                )
                card.setVisible(matched)
                if matched:
                    visible_count += 1

            section = self.group_sections[group_name]
            header = self.group_headers[group_name]
            body = self.group_bodies[group_name]
            if query:
                section.setVisible(visible_count > 0)
                if visible_count > 0:
                    body.setVisible(True)
                    header.setArrowType(Qt.DownArrow)
            else:
                section.setVisible(True)
                expanded = self._state is None or group_name not in self._state.collapsed_groups
                header.blockSignals(True)
                header.setChecked(expanded)
                header.blockSignals(False)
                header.setArrowType(Qt.DownArrow if expanded else Qt.RightArrow)
                body.setVisible(expanded)

    def _on_group_item_clicked(self, item: QListWidgetItem) -> None:
        group_name = item.data(Qt.UserRole)
        if not isinstance(group_name, str) or group_name not in self.group_sections:
            return
        if self.search_input.text().strip() and self.group_sections[group_name].isHidden():
            self.search_input.clear()
        self.set_group_expanded(group_name, True)
        self.active_group = group_name
        self.workspace_container.adjustSize()
        self.workspace_layout.activate()
        section = self.group_sections[group_name]
        self.scroll_area.verticalScrollBar().setValue(section.y())
        self.scroll_area.ensureWidgetVisible(section, 0, 12)

    def _on_card_value_changed(self, dotted_key: str, value: Any) -> None:
        if self._state is None:
            return
        self._pending_updates[dotted_key] = value
        self._refresh_dirty_summary()
        self._debounce_timer.start(self.DEBOUNCE_MS)

    def _flush_pending_updates(self) -> None:
        if not self._pending_updates or self._state is None:
            return
        updates = dict(self._pending_updates)
        self._pending_updates.clear()
        ok, msg = self._backend.set_and_reload(
            self._state.node_ns, updates, mode=self._current_mode
        )
        self._state.connected = ok
        if ok:
            self._state.status_message = "LIVE / RELOADED ({})".format(msg)
            self._set_status("live", "LIVE", self._state.status_message)
        else:
            self._state.status_message = "Reload failed: {}".format(msg)
            self._set_status("error", "ERROR", self._state.status_message)

    def _count_modified(self) -> int:
        if self._state is None:
            return 0
        return sum(
            1
            for entry in self._state.entries
            if (not entry.readonly) and (entry.value != entry.original_value)
        )

    def _refresh_dirty_summary(self) -> None:
        has_state = self._state is not None
        modified_count = self._count_modified()
        self.modified_count_badge.setText("{} modified".format(modified_count))
        self.modified_count_badge.setVisible(modified_count > 0)

        self.save_button.setEnabled(has_state)
        self.save_as_button.setEnabled(has_state)
        self.revert_button.setEnabled(has_state and modified_count > 0)
        self.expand_all_button.setEnabled(has_state and bool(self.group_headers))
        self.collapse_all_button.setEnabled(has_state and bool(self.group_headers))

        if self._state is None:
            self.setWindowTitle("ROS1 Parameter Tuner")
        else:
            dirty_suffix = " *" if modified_count > 0 else ""
            self.setWindowTitle("ROS1 Parameter Tuner - {}{}".format(self._state.node_ns, dirty_suffix))

    def refresh_nodes(self, select_current: bool = True) -> None:
        """Query the backend for tunable ROS1 nodes and populate the sidebar list."""
        self.nodes_list.clear()
        try:
            self._discovered_nodes = list(self._backend.discover_tunable_nodes())
        except Exception:
            self._discovered_nodes = []

        for node in self._discovered_nodes:
            tag = "dynrec" if node.mode == "dynamic_reconfigure" else "reload"
            item = QListWidgetItem("{} [{}]".format(node.namespace, tag))
            item.setData(Qt.UserRole, node)
            if node.config_file:
                item.setToolTip(node.config_file)
            self.nodes_list.addItem(item)

        if select_current:
            self._highlight_matching_node()

    def _highlight_matching_node(self) -> None:
        self.nodes_list.blockSignals(True)
        try:
            self.nodes_list.clearSelection()
            self.nodes_list.setCurrentRow(-1)
            if self._state is None:
                return
            for row in range(self.nodes_list.count()):
                item = self.nodes_list.item(row)
                node = item.data(Qt.UserRole)
                if (
                    isinstance(node, NodeTarget)
                    and node.namespace == self._state.node_ns
                    and node.mode == self._current_mode
                ):
                    self.nodes_list.setCurrentRow(row)
                    break
        finally:
            self.nodes_list.blockSignals(False)

    def _confirm_discard_unsaved(self) -> bool:
        if self._state is None or not self._state.has_unsaved_changes():
            return True
        choice = QMessageBox.question(
            self,
            "Unsaved Changes",
            "Save changes to YAML before switching?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if choice == QMessageBox.Save:
            return self.save_yaml()
        return choice == QMessageBox.Discard

    def _on_node_item_clicked(self, item: QListWidgetItem) -> None:
        node = item.data(Qt.UserRole)
        if not isinstance(node, NodeTarget):
            return
        if (
            self._state is not None
            and node.namespace == self._state.node_ns
            and node.mode == self._current_mode
        ):
            return
        if not self._confirm_discard_unsaved():
            self._highlight_matching_node()
            return
        if not self.load_node_target(node):
            self._highlight_matching_node()

    def load_node_target(self, target: NodeTarget) -> bool:
        """Load parameters for a discovered NodeTarget (~reload_params or dynamic_reconfigure)."""
        if target.mode == "dynamic_reconfigure" and (
            not target.config_file or not os.path.isfile(target.config_file)
        ):
            try:
                entries = self._backend.load_dynamic_reconfigure_entries(target.namespace)
            except Exception as exc:
                self._set_status("error", "ERROR", "Failed to load {}: {}".format(target.namespace, exc))
                return False
            new_state = TunerState(
                node_ns=target.namespace,
                config_path=target.config_file or "",
                entries=entries,
                backend=self._backend,
            )
            new_state.status_message = "Loaded {} parameter(s) from {}".format(
                len(entries), target.namespace
            )
            self.set_state(new_state, mode="dynamic_reconfigure")
            return True

        if target.config_file and os.path.isfile(target.config_file):
            return self.load_config_file(
                target.config_file, node_ns=target.namespace, mode=target.mode
            )

        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Open YAML Config for {}".format(target.namespace),
            "",
            "YAML Files (*.yaml *.yml);;All Files (*)",
        )
        if chosen:
            return self.load_config_file(chosen, node_ns=target.namespace, mode=target.mode)

        self._set_status(
            "error",
            "ERROR",
            "No YAML config path found for {} — click Open YAML...".format(target.namespace),
        )
        return False

    def _on_open_yaml_clicked(self) -> None:
        if not self._confirm_discard_unsaved():
            return
        start_dir = ""
        if self._state is not None and self._state.config_path:
            start_dir = os.path.dirname(self._state.config_path)
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Open YAML Config",
            start_dir,
            "YAML Files (*.yaml *.yml);;All Files (*)",
        )
        if chosen:
            self.load_config_file(chosen, mode="reload_params")

    def load_config_file(
        self,
        path: str,
        node_ns: Optional[str] = None,
        mode: Optional[str] = None,
    ) -> bool:
        """Load YAML parameter entries from disk and sync live ROS parameter values."""
        try:
            entries = load_yaml_entries(path)
        except Exception as exc:
            self._set_status("error", "ERROR", "Failed to open YAML: {}".format(exc))
            return False

        target_ns = node_ns if node_ns is not None else (self._state.node_ns if self._state is not None else "/")
        target_mode = (
            mode
            if mode is not None
            else ("reload_params" if node_ns is None else self._current_mode)
        )
        try:
            live = self._backend.fetch_live_values(target_ns, entries)
        except Exception:
            live = {}

        for entry in entries:
            if entry.readonly or entry.dotted_key not in live:
                continue
            try:
                entry.value = _coerce_live_value(live[entry.dotted_key], entry.value_type)
            except (TypeError, ValueError):
                pass

        new_state = TunerState(
            node_ns=target_ns,
            config_path=path,
            entries=entries,
            backend=self._backend,
        )
        new_state.status_message = "Loaded {}".format(os.path.basename(path))
        self.set_state(new_state, mode=target_mode)
        return True

    def _flush_if_pending(self) -> None:
        if self._debounce_timer.isActive():
            self._debounce_timer.stop()
        if self._pending_updates:
            self._flush_pending_updates()

    def save_yaml(self) -> bool:
        """Save current parameter values to the active YAML path preserving comments."""
        if self._state is None:
            return False

        config_path = (self._state.config_path or "").strip()
        if not config_path:
            msg = "No YAML config path set — click Save As... to export."
            self._state.status_message = msg
            self.status_message_label.setText(msg)
            self.status_message_label.setToolTip(msg)
            return False

        self._flush_if_pending()

        ok = self._state.save_to_file()
        if ok:
            for card in self.cards_by_key.values():
                card.refresh_dirty_state()
            self._refresh_dirty_summary()
            pill_state = "live" if self._state.connected else "error"
            pill_text = "LIVE" if self._state.connected else "ERROR"
            self._set_status(pill_state, pill_text, self._state.status_message)
        else:
            self._set_status("error", "ERROR", self._state.status_message)
        return ok

    def save_yaml_as(self, dest_path: Optional[str] = None) -> bool:
        """Export current parameters to a chosen YAML path (preserving comments when copying)."""
        if self._state is None:
            return False

        if dest_path is None:
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                "Save YAML As",
                self._state.config_path or "",
                "YAML Files (*.yaml *.yml);;All Files (*)",
            )
            if not chosen:
                return False
            dest_path = chosen

        self._flush_if_pending()

        src_path = (self._state.config_path or "").strip()
        try:
            if src_path and os.path.isfile(src_path):
                if os.path.abspath(dest_path) != os.path.abspath(src_path):
                    shutil.copyfile(src_path, dest_path)
                save_yaml_preserving_comments(dest_path, self._state.entries)
            else:
                _write_yaml_atomically(dest_path, _entries_to_nested_dict(self._state.entries))
        except Exception as exc:
            msg = "Save failed: {}".format(exc)
            self._state.status_message = msg
            self._set_status("error", "ERROR", msg)
            return False

        self._state.config_path = dest_path
        for entry in self._state.entries:
            if not entry.readonly:
                entry.original_value = entry.value
        for card in self.cards_by_key.values():
            card.refresh_dirty_state()

        self._update_config_path_label(dest_path)
        self._state.status_message = "Saved to {}".format(dest_path)
        pill_state = "live" if self._state.connected else "error"
        pill_text = "LIVE" if self._state.connected else "ERROR"
        self._set_status(pill_state, pill_text, self._state.status_message)
        self._refresh_dirty_summary()
        return True

    def revert_all(self) -> None:
        """Restore all parameter cards to original values and push them to ROS."""
        if self._state is None:
            return

        self._debounce_timer.stop()
        self._pending_updates.clear()

        updates: Dict[str, Any] = {}
        for entry in self._state.entries:
            if not entry.readonly:
                entry.value = entry.original_value
                updates[entry.dotted_key] = entry.original_value
            card = self.cards_by_key.get(entry.dotted_key)
            if card is not None:
                card.set_value(entry.original_value)

        if updates:
            ok, msg = self._backend.set_and_reload(
                self._state.node_ns, updates, mode=self._current_mode
            )
            self._state.connected = ok
            if ok:
                self._state.status_message = "Reverted to YAML values and reloaded"
                self._set_status("live", "LIVE", self._state.status_message)
            else:
                self._state.status_message = "Reload failed: {}".format(msg)
                self._set_status("error", "ERROR", self._state.status_message)
        else:
            self._state.status_message = "Nothing to revert"
            pill_state = "live" if self._state.connected else "error"
            pill_text = "LIVE" if self._state.connected else "ERROR"
            self._set_status(pill_state, pill_text, self._state.status_message)

        self._refresh_dirty_summary()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Prompt Save / Discard / Cancel when closing with unsaved YAML changes."""
        if self._state is not None and self._state.has_unsaved_changes():
            choice = QMessageBox.question(
                self,
                "Unsaved Changes",
                "You have unsaved parameter changes. Save before closing?",
                QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
                QMessageBox.Save,
            )
            if choice == QMessageBox.Cancel:
                event.ignore()
                return
            if choice == QMessageBox.Save:
                if not self.save_yaml():
                    event.ignore()
                    return
        self._debounce_timer.stop()
        super().closeEvent(event)
