# ROS1-TUI-Tunner PyQt5 GUI Extension Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend `ROS1-TUI-Tunner` (`ros1_tui_tunner`) with a compact, RViz-companion **2-column PyQt5 Desktop GUI** (`scripts/tuner_gui`) designed with `/uiux-designer` (Slate dark palette, WCAG-compliant contrast, Slider + Editable Min/Max + SpinBox + Reset cards, dual `~reload_params` + `dynamic_reconfigure` support, no built-in visualizer since RViz is already used), while preserving the existing `curses` TUI (`scripts/tuner`) for SSH.

**Architecture:** Reuse the existing `yaml_store.py`, `ros_backend.py`, and `tuner_state.py` core modules in `src/ros1_tui_tunner/` instead of duplicating them under `scripts/`. Extend `ros_backend.py` with `dynamic_reconfigure` discovery/update support alongside `~reload_params` (`std_srvs/Trigger`), then add `src/ros1_tui_tunner/ui/` (`theme.py`, `param_card.py`, `main_window.py`) and `scripts/tuner_gui`. A compact 2-column `QSplitter` layout (Node/YAML/Actions sidebar + Searchable grouped `ParamCard` workspace) keeps screen footprint small next to RViz, with 50 ms `QTimer` debouncing so rapid slider drags never flood ROS or freeze the Qt thread.

**Architecture Diagram:**

```mermaid
flowchart LR
    subgraph "Qt Main Thread (src/ros1_tui_tunner/ui/)"
        CLI["scripts/tuner_gui"] --> MW["main_window.py (2-Col QSplitter + Slate Dark QSS)"]
        MW --> Cards["param_card.py (Slider + Min/Max + SpinBox + Reset)"]
        MW -- "50 ms QTimer debounce" --> State["tuner_state.py (Existing State + Decimal Step)"]
    end

    subgraph "Core & ROS Bridge (src/ros1_tui_tunner/)"
        State --> YAML["yaml_store.py (Comment-Preserving Save)"]
        State --> Backend["ros_backend.py (~reload_params + dynamic_reconfigure)"]
    end

    subgraph "ROS1 Noetic Network (RViz runs separately)"
        Backend <-- "rospy.set_param + Trigger / Reconfigure" --> Nodes["Target ROS1 Nodes"]
    end
```

**Tech Stack:** ROS1 Noetic (Catkin, `rospy`, `rosparam`, `rosservice`, `std_srvs`, `dynamic_reconfigure`), Python 3.8+, `PyQt5` (`python3-pyqt5`), `PyYAML`, `unittest` (`QT_QPA_PLATFORM=offscreen`), `pytest`.

**Spec / Roadmap:** Reconciles [UI-Tunner-plan.md](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/UI-Tunner-plan.md) with [ROS1-TUI-Tunner](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/README.md) and explicit user scope (no visualizer panel — RViz is used separately; UI/UX guided by `uiux-designer`).

## Global Constraints

- **Package & Python Compatibility:** Keep repository name `ROS1-TUI-Tunner`, ROS/Python package name `ros1_tui_tunner`, and Python 3.8+ syntax (`typing.Optional`, `List`, `Dict`, `Tuple` — no Python 3.10+ `X | Y` unions).
- **Zero Extra `pip` Dependencies:** Use only libraries present in `ubuntu20-noetic` (`PyQt5`, `PyYAML`, `rospy`, `rosparam`, `dynamic_reconfigure`, `std_srvs`, Python stdlib). Do not require `pyqtgraph` or `ruamel.yaml`.
- **No Visualizer in Tuner:** Do not build a 2D/3D plot or point-cloud/marker visualizer panel; the UI sits alongside RViz in a compact 2-column layout.
- **UI/UX Design System (`uiux-designer`):** Slate dark theme (`#0F172A` background, `#1E293B` cards, `#334155` borders, `#3B82F6` primary/focus, `#F1F5F9` primary text, `#CBD5E1` secondary text for >= 4.5:1 contrast), monospace font for numeric/key fields, `Qt.PointingHandCursor` on clickable controls, clear visible focus rings, no emoji icons (SVG/vector or plain text badges only), and status badges pairing color with text (`LIVE`, `MODIFIED`, `ERROR`).
- **Preserve Existing TUI & Tests:** `scripts/tuner` (`curses` TUI) and all 18 existing tests in `tests/` must continue to pass without regression.
- **Comment-Preserving YAML Saves:** Writing `.yaml` files must continue using `save_yaml_preserving_comments` in `yaml_store.py`.

## Review Focus

- **Slider drag flooding ROS / recursive SpinBox↔Slider signals:** Rapid `QSlider` drags must be debounced (`QTimer`, 50 ms) before calling `set_and_reload`, and programmatic sync between `QSlider` and `QDoubleSpinBox`/`QSpinBox` must guard signals so neither triggers infinite recursion or duplicate RPCs (pinned in Task 2 & Task 3: `test_param_card_slider_sync_avoids_duplicate_signals`, `test_main_window_debounces_rapid_edits`).
- **Invalid or inverted `Min >= Max` bounds on `ParamCard`:** Editing `Min >= Max` or entering non-numeric text in the bounds inputs must revert/clamp safely without dividing by zero when mapping values to `QSlider` ticks `0..1000` (pinned in Task 2: `test_param_card_rejects_inverted_bounds_without_zero_division`).
- **Saving when tuning a `dynamic_reconfigure` node without a `.yaml` path:** Clicking Save when `config_path` is empty (`dynamic_reconfigure` node with no loaded YAML) must prompt for a destination or show a clean status message instead of raising `FileNotFoundError` / `TypeError` (pinned in Task 3: `test_main_window_handles_missing_config_path_on_save`).
- **Keyboard shortcuts & focus accessibility (`Ctrl+S`, `Ctrl+F`, Tab order):** Pressing `Ctrl+F` focuses the search box, `Ctrl+S` triggers Save YAML, and `closeEvent` prompts before losing unsaved edits (pinned in Task 3: `test_main_window_search_and_shortcuts`).
- **Headless verification in CI / container (`QT_QPA_PLATFORM=offscreen`):** All PyQt5 widget tests must run with `unittest` under `QT_QPA_PLATFORM=offscreen` without requiring a physical display or live `roscore` (pinned in Tasks 2, 3, 4).

---

### Task 1: Package Dependencies, Bounds Metadata, and Dual `~reload_params` + `dynamic_reconfigure` Backend

**Files:**
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/package.xml:10-20`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/CMakeLists.txt:4-18`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/setup.py:1-9`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/yaml_store.py:12-26`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ros_backend.py:1-145`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_yaml_store.py`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_ros_client.py`

**Interfaces:**
- Consumes: Existing `ParamEntry`, `NodeTarget`, `RospyBackend`.
- Produces:
  - `ParamEntry` extended with optional defaults: `min_val: Optional[float] = None`, `max_val: Optional[float] = None`, `description: str = ""`
  - `default_bounds_for_entry(entry: ParamEntry) -> Tuple[float, float]` in `yaml_store.py`
  - `NodeTarget` extended with `mode: str = "reload_params"` (`"reload_params" | "dynamic_reconfigure"`)
  - `RospyBackend.load_dynamic_reconfigure_entries(namespace: str) -> List[ParamEntry]`
  - `RospyBackend.set_and_reload(namespace: str, updates: Dict[str, Any], mode: str = "reload_params") -> Tuple[bool, str]`

- [ ] **Step 1: Write failing unit tests for bounds metadata and dual discovery/update**

Add tests in `tests/test_yaml_store.py` (`test_default_bounds_for_entry_handles_zero_positive_and_negative`) and `tests/test_ros_client.py` (`test_discover_finds_both_reload_params_and_dynamic_reconfigure`, `test_dynamic_reconfigure_load_and_update`).

- [ ] **Step 2: Run tests to verify failure**

Run: `PYTHONPATH=/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src pytest /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_yaml_store.py /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_ros_client.py -v`
Expected: FAIL with `ImportError` / `AttributeError` on `default_bounds_for_entry` and `load_dynamic_reconfigure_entries`.

- [ ] **Step 3: Update `package.xml`, `CMakeLists.txt`, `setup.py`, `yaml_store.py`, and `ros_backend.py`**

- Add `dynamic_reconfigure`, `rosparam`, `python3-pyqt5` to `package.xml`; add `dynamic_reconfigure` to `CMakeLists.txt` (`find_package`, `CATKIN_DEPENDS`) and `scripts/tuner_gui` to `catkin_install_python`; add `"ros1_tui_tunner.ui"` to `packages` in `setup.py`.
- Add `min_val`, `max_val`, `description` (with defaults) and `default_bounds_for_entry(entry)` to `yaml_store.py`:
  - Explicit `entry.min_val`/`entry.max_val` (when `min_val < max_val`) take precedence.
  - Otherwise for `int`: `v == 0 -> (-10.0, 10.0)`, `v > 0 -> (0.0, max(10.0, float(v) * 3.0))`, `v < 0 -> (float(v) * 3.0, abs(float(v)) * 3.0)`.
  - For `float`: `v == 0 -> (-1.0, 1.0)`, `v > 0 -> (0.0, max(1.0, float(v) * 3.0))`, `v < 0 -> (float(v) * 3.0, abs(float(v)) * 3.0)`.
- Extend `ros_backend.py`:
  - Discover both `*/reload_params` (`std_srvs/Trigger`, `mode="reload_params"`) and `*/set_parameters` (`dynamic_reconfigure/Reconfigure`, `mode="dynamic_reconfigure"`).
  - Deduplicate if a node exposes both (prefer `"reload_params"` when `~config_file` is present, or list distinctly by `(namespace, mode)`).
  - Add `load_dynamic_reconfigure_entries(namespace)` and `dynamic_reconfigure` update path inside `_Ros1Transport` (lazy-imported so unit tests run without `roscore`).

- [ ] **Step 4: Run tests to verify pass**

Run:
```bash
PYTHONPATH=/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src pytest /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests -v
```
Expected: All existing 18 tests + new Task 1 tests PASS.

- [ ] **Step 5: Commit Task 1**

```bash
git add package.xml CMakeLists.txt setup.py src/ros1_tui_tunner/yaml_store.py src/ros1_tui_tunner/ros_backend.py tests/test_yaml_store.py tests/test_ros_client.py
git commit -m "feat(ros1_tui_tunner): support dynamic_reconfigure and param bounds metadata"
```

---

### Task 2: UI/UX Dark Theme QSS (`ui/theme.py`) and `ParamCard` Widget (`ui/param_card.py`)

**Files:**
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ui/__init__.py`
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ui/theme.py`
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ui/param_card.py`
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_param_card.py`

**Interfaces:**
- Consumes: `ParamEntry`, `default_bounds_for_entry` from `yaml_store.py`.
- Produces:
  - `DARK_THEME_QSS: str`, `make_svg_icon(svg_body: str, color: str) -> QIcon` in `ui/theme.py`
  - `ParamCard(QFrame)` in `ui/param_card.py` with Qt signals:
    - `value_changed = pyqtSignal(str, object)` (`dotted_key`, new scalar value)
  - Methods: `set_value(value: Any)`, `set_bounds(min_val: float, max_val: float)`, `refresh_dirty_state()`, `reset_to_original()`.

- [ ] **Step 1: Write failing `unittest.TestCase` tests in `tests/test_param_card.py`**

Test under `QT_QPA_PLATFORM=offscreen`:
- `test_param_card_slider_sync_avoids_duplicate_signals` (dragging slider updates spinbox and emits `value_changed` cleanly; programmatic `set_value` emits zero signals).
- `test_param_card_rejects_inverted_bounds_without_zero_division` (editing `Min >= Max` reverts safely and slider remains usable).
- `test_param_card_reset_button_restores_original_value` (clicking `Reset` restores `entry.original_value` and emits `value_changed`).
- `test_param_card_supports_bool_str_and_readonly_entries`.

- [ ] **Step 2: Run test in `ubuntu20-noetic` to verify failure**

Run:
```bash
distrobox enter ubuntu20-noetic -- bash -c "QT_QPA_PLATFORM=offscreen PYTHONPATH=/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src python3 -m unittest /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_param_card.py -v"
```
Expected: FAIL with `ModuleNotFoundError: No module named 'ros1_tui_tunner.ui'`.

- [ ] **Step 3: Implement `ui/__init__.py`, `ui/theme.py`, and `ui/param_card.py`**

Apply `uiux-designer` guidelines:
- `ui/theme.py`:
  - Colors: `#0F172A` window, `#1E293B` cards/panels, `#334155` crisp 1px borders, `#0B1220` input wells, `#3B82F6` primary/focus rings (`#2563EB` hover), `#F1F5F9` primary text, `#CBD5E1` secondary text (>= 4.5:1 contrast), `#22C55E` live, `#F59E0B` modified, `#EF4444` error.
  - Fonts: `"Fira Sans", "Ubuntu", "DejaVu Sans", sans-serif` for UI, `"Fira Code", "JetBrains Mono", "DejaVu Sans Mono", monospace` for keys, numbers, and min/max fields.
  - Visible `:focus` borders (`2px solid #3B82F6`) on buttons, inputs, spinboxes, and slider handles; consistent padding (`12px` card padding, `8px` spacing) and `min-height: 28px` on clickable controls.
  - Clean inline Lucide-style SVG icon helper (using `PyQt5.QtSvg` if installed, or `QPainter` QPixmap fallback — zero emojis).
- `ui/param_card.py`:
  - Header row: Parameter name (`13px` bold `#F1F5F9`), type tag (`float`/`int`/`bool`/`str`), `"MODIFIED"` pill badge (color + text, visible only when dirty), and `Reset` button (`Qt.PointingHandCursor`, disabled when clean). Optional muted description line/tooltip.
  - Numeric (`float`/`int`): Labeled `Min` `QLineEdit` + `QSlider(0..1000)` + Labeled `Max` `QLineEdit` + `QDoubleSpinBox` (decimals=4) / `QSpinBox` (auto-expands bounds if typed spinbox value exceeds `[min, max]`).
  - `bool`: `QCheckBox` with explicit `"Enabled"` / `"Disabled"` label text.
  - `str`: `QLineEdit` emitting on `editingFinished`.
  - `readonly`: disabled `[read-only]` value label.
  - Strict `_syncing` re-entrancy guard around slider ↔ spinbox updates.

- [ ] **Step 4: Run `test_param_card.py` in `ubuntu20-noetic` to verify pass**

Run the exact Step 2 command.
Expected: 4 passed (`OK`).

- [ ] **Step 5: Commit Task 2**

```bash
git add src/ros1_tui_tunner/ui/__init__.py src/ros1_tui_tunner/ui/theme.py src/ros1_tui_tunner/ui/param_card.py tests/test_param_card.py
git commit -m "feat(ros1_tui_tunner): add uiux-designer Dark Theme QSS and ParamCard widget"
```

---

### Task 3: Compact 2-Column `MainWindow` (`ui/main_window.py`) for Side-by-Side RViz Tuning

**Files:**
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ui/main_window.py`
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_main_window.py`

**Interfaces:**
- Consumes: `TunerState` (`tuner_state.py`), `NodeTarget`, `ParamBackend` (`ros_backend.py`), `load_yaml_entries` (`yaml_store.py`), `ParamCard` & `DARK_THEME_QSS` (`ui/param_card.py`, `ui/theme.py`).
- Produces:
  - `MainWindow(QMainWindow)` accepting `(backend: ParamBackend, initial_state: Optional[TunerState] = None, initial_mode: str = "reload_params")`.

- [ ] **Step 1: Write failing tests in `tests/test_main_window.py`**

Test under `QT_QPA_PLATFORM=offscreen` using a stub backend:
- `test_main_window_debounces_rapid_edits_into_single_backend_push` (rapid card changes queue into pending dict and flush once after 50 ms debounce timer).
- `test_main_window_search_and_shortcuts` (typing `"eps"` filters cards cleanly; `Ctrl+F` focuses search box; group jump filters/scrolls cleanly).
- `test_main_window_handles_missing_config_path_on_save` (`dynamic_reconfigure` target with `config_path=""` handles Save without crashing).
- `test_main_window_revert_restores_cards_and_pushes_backend`.

- [ ] **Step 2: Run test in `ubuntu20-noetic` to verify failure**

Run:
```bash
distrobox enter ubuntu20-noetic -- bash -c "QT_QPA_PLATFORM=offscreen PYTHONPATH=/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src python3 -m unittest /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_main_window.py -v"
```
Expected: FAIL with `ModuleNotFoundError: No module named 'ros1_tui_tunner.ui.main_window'`.

- [ ] **Step 3: Implement `MainWindow` in `ui/main_window.py`**

Compact 2-column `QSplitter` (designed to sit cleanly beside RViz with ~820x680 default size):
- **Left Sidebar (`240–280px`):**
  - Section 1: **ROS Nodes** (`Refresh` button + `QListWidget` showing node namespace and `[reload]`/`[dynrec]` tag).
  - Section 2: **Config File** (current `.yaml` path label + `Open YAML...` button).
  - Section 3: **Groups** (clickable group list showing parameter counts, clicking scrolls smoothly to that group).
  - Bottom sticky action stack: Primary CTA **`Save YAML`** (`Ctrl+S`), **`Save As...`**, **`Revert All`**.
- **Right Workspace:**
  - Top Toolbar: Search input (`Ctrl+F`, placeholder `"Filter parameters..."` + clear button), `Expand All` / `Collapse All` buttons, live status pill (`LIVE` / `ERROR` + message), and `"N modified"` badge.
  - `QScrollArea` with collapsible group sections (`QToolButton` header + `QVBoxLayout` of `ParamCard`s).
  - 50 ms `QTimer` (`setSingleShot(True)`) batching pending edits before calling `backend.set_and_reload(..., mode=self._current_mode)`.
- `closeEvent` prompting `Save / Discard / Cancel` if `state.has_unsaved_changes()`.

- [ ] **Step 4: Run `test_main_window.py` in `ubuntu20-noetic` to verify pass**

Run the exact Step 2 command.
Expected: 4 passed (`OK`).

- [ ] **Step 5: Commit Task 3**

```bash
git add src/ros1_tui_tunner/ui/main_window.py tests/test_main_window.py
git commit -m "feat(ros1_tui_tunner): add compact 2-column PyQt5 MainWindow for RViz workflow"
```

---

### Task 4: Terminal Mode Selector (`scripts/tuner`), `scripts/tuner_gui` Shortcut, Docs (`README.md`), and Full Verification

**Files:**
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tui_app.py`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/scripts/tuner`
- Create: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/scripts/tuner_gui` (`chmod +x`)
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_tui_app.py`
- Modify: `/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/README.md`

**Interfaces:**
- Consumes: `build_state_from_config` (`tui_app.py`), `RospyBackend` (`ros_backend.py`), lazy-imported `DARK_THEME_QSS` (`ui/theme.py`) & `MainWindow` (`ui/main_window.py`).
- Produces:
  - `parse_cli_args` supporting `--tui`, `--gui`, `--ui {ask,tui,gui}`
  - `resolve_ui_mode(requested_mode: str, has_display: bool, is_ssh: bool, pyqt_available: bool, input_fn: Callable[[str], str] = input) -> str`
  - Unified terminal selector on `rosrun ros1_tui_tunner tuner` (lazy-imports PyQt5 only when GUI is chosen) plus direct shortcut `rosrun ros1_tui_tunner tuner_gui`.

- [ ] **Step 1: Write failing tests in `tests/test_tui_app.py` for mode selection and CLI flags**

Add tests:
- `test_parse_cli_args_supports_tui_and_gui_flags` (`--tui` -> `ui="tui"`, `--gui` -> `ui="gui"`, default -> `"ask"`).
- `test_resolve_ui_mode_respects_prompt_default_ssh_and_lazy_fallback` (pressing Enter over SSH/no DISPLAY picks `"tui"`; pressing Enter on Desktop with DISPLAY+PyQt picks `"gui"`; typing `"2"` picks `"gui"`; choosing GUI when `has_display=False` falls back cleanly to `"tui"`).

- [ ] **Step 2: Run `test_tui_app.py` to verify failure**

Run: `PYTHONPATH=/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src pytest /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_tui_app.py -v`
Expected: FAIL with `ImportError` / `AttributeError` on `resolve_ui_mode`.

- [ ] **Step 3: Implement `resolve_ui_mode`, update `scripts/tuner`, create `scripts/tuner_gui`, and update `README.md`**

- In `tui_app.py`: extend `parse_cli_args` (`--tui`, `--gui`, `--ui`) and implement `resolve_ui_mode(...)` showing `[1] TUI (Terminal / SSH)` / `[2] GUI (PyQt5 Desktop)` on the terminal before importing PyQt5.
- In `scripts/tuner`: resolve UI mode first; **only if `"gui"`** is selected, lazily import `PyQt5.QtWidgets`, `ros1_tui_tunner.ui.theme`, and `ros1_tui_tunner.ui.main_window`, initialize `rospy.init_node("ros1_tui_tunner_gui", anonymous=True, disable_signals=True)` with `SIGINT` quit hook, and launch `MainWindow`; otherwise run `curses.wrapper(run_tui, ...)` with zero PyQt5 import overhead.
- Create `scripts/tuner_gui` (`chmod +x`) as a thin launcher forcing `--gui` mode.
- Update `README.md` documenting the interactive terminal selector on `rosrun ros1_tui_tunner tuner`, `--tui` / `--gui` flags, `tuner_gui`, dual `~reload_params` + `dynamic_reconfigure` support, and RViz side-by-side workflow.

- [ ] **Step 4: Run complete verification across Catkin build, Noetic offscreen Qt tests, and host pytest**

Run:
```bash
distrobox enter ubuntu20-noetic -- bash -c "unset ROS_DISTRO ROS_VERSION ROS_PYTHON_VERSION AMENT_PREFIX_PATH CMAKE_PREFIX_PATH PYTHONPATH LD_LIBRARY_PATH && source /opt/ros/noetic/setup.bash && cd /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws && catkin_make && source devel/setup.bash && QT_QPA_PLATFORM=offscreen python3 -m unittest src/ROS1-TUI-Tunner/tests/test_param_card.py src/ROS1-TUI-Tunner/tests/test_main_window.py -v && rosrun ros1_tui_tunner tuner_gui --help && rosrun ros1_tui_tunner tuner --help"
PYTHONPATH=/home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src pytest /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_yaml_store.py /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_ros_client.py /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_tui_state.py /home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/tests/test_tui_app.py -v
```
Expected: `catkin_make` passes cleanly, all `unittest` Qt tests pass under `QT_QPA_PLATFORM=offscreen`, `rosrun ros1_tui_tunner tuner_gui --help` and `tuner --help` succeed, and non-Qt `pytest` suite passes.

- [ ] **Step 5: Commit Task 4**

```bash
git add src/ros1_tui_tunner/tui_app.py scripts/tuner scripts/tuner_gui tests/test_tui_app.py README.md
git commit -m "feat(ros1_tui_tunner): add terminal TUI/GUI mode selector with lazy PyQt5 launch"
```
