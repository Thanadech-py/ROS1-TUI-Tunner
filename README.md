# ROS1-TUI-Tunner (`ros1_tui_tunner`)

A universal parameter tuner for ROS1 nodes featuring both a lightweight **`curses` Terminal UI (TUI)** and a dark-themed **PyQt5 Desktop GUI** designed to sit side-by-side with RViz.

- **Zero-overhead TUI mode:** Runs in any terminal or SSH session using Python's standard library `curses` and `PyYAML`—PyQt5 is **never imported** unless GUI mode is selected.
- **Dual ROS1 backend support:**
  - **`~reload_params` + `.yaml`:** Updates parameters on the ROS Parameter Server, calls `~reload_params` (`std_srvs/Trigger`), and saves tuned values back to `.yaml` while preserving `#` comments and key order.
  - **`dynamic_reconfigure` (GUI mode):** Auto-discovers nodes exposing `*/set_parameters` (`dynamic_reconfigure/Reconfigure`), renders typed controls with min/max slider bounds and parameter descriptions, pushes updates live, and lets you export snapshots with `Save As...`.

## Setup

Requires ROS1 (`rospy`, `std_srvs`, `dynamic_reconfigure`, `rospkg`, `rosservice`) and `python3-yaml`.  
For the optional desktop GUI mode, `python3-pyqt5` is also required (already standard on Ubuntu 20.04 ROS Noetic desktop installs).

1. Place this repository inside your Catkin workspace `src/` directory:
   ```bash
   cd ~/catkin_ws/src
   git clone <repo-url> ROS1-TUI-Tunner
   ```
2. Build and source the workspace:
   ```bash
   cd ~/catkin_ws
   catkin_make
   source devel/setup.bash
   ```

## Preparing a Target Node

`ros1_tui_tunner` discovers nodes automatically using either of two ROS1 mechanisms:

### Option A: `~reload_params` + `.yaml` (Supported in both TUI & GUI)

1. **Expose `~reload_params` (Required):** Load the node's `.yaml` parameters into its private namespace and advertise a private service `~reload_params` of type `std_srvs/Trigger` that re-reads parameters from the private namespace (`ros::NodeHandle("~")` in C++ or `rospy.get_param("~...")` in Python) and returns `success=True`.
2. **Set `~config_file` (Optional, for zero-flag discovery):** Set `~config_file` to the node's `.yaml` path in your `.launch` file:
   ```xml
   <node pkg="my_pkg" type="my_node" name="my_node" output="screen">
     <rosparam command="load" file="$(find my_pkg)/config/my_node.yaml"/>
     <param name="config_file" value="$(find my_pkg)/config/my_node.yaml"/>
   </node>
   ```
   If `~config_file` is omitted, the node is still discovered and you will be prompted for the `.yaml` path (or you can pass `--config`).

### Option B: `dynamic_reconfigure` (Supported in GUI mode)

Any standard `dynamic_reconfigure` server advertising `<node>/set_parameters` (`dynamic_reconfigure/Reconfigure`) is discovered automatically (tagged `[dynrec]` in the GUI node list) with no `.yaml` file required.

## Usage

Start your ROS master and target node (live or with `rosbag play --loop <file.bag>`), then launch the tuner:

### Interactive Mode Selector (`tuner`)

```bash
rosrun ros1_tui_tunner tuner
```

Running `tuner` displays a lightweight terminal selector **before** importing PyQt5:

```text
Select UI mode:
  [1] TUI (Terminal / SSH)
  [2] GUI (PyQt5 Desktop) [default]
```

- On a local desktop (`DISPLAY` present, not SSH, `PyQt5` installed), pressing `Enter` launches the PyQt5 GUI (`[2]`).
- Over SSH or in a headless terminal (`no DISPLAY` or `PyQt5` missing), pressing `Enter` defaults to TUI (`[1]`), and choosing GUI falls back cleanly to TUI.

### Direct Flags & GUI Shortcut (`tuner_gui`)

```bash
# Force Terminal UI (never imports PyQt5; ideal for SSH)
rosrun ros1_tui_tunner tuner --tui

# Force PyQt5 GUI (falls back to TUI if DISPLAY/PyQt5 unavailable)
rosrun ros1_tui_tunner tuner --gui
# Or use --ui {ask,tui,gui}
rosrun ros1_tui_tunner tuner --ui gui

# Direct GUI shortcut command
rosrun ros1_tui_tunner tuner_gui
```

You can also target a specific node directly via CLI flags (or ROS private params `~node` / `~config`):

```bash
rosrun ros1_tui_tunner tuner --node /my_node --config /path/to/my_node.yaml
rosrun ros1_tui_tunner tuner_gui --node /my_dynrec_node
```

*(If `~config_file` is already set on `/my_node`, `--node /my_node` alone is enough.)*

## GUI Mode & RViz Side-by-Side Workflow

The PyQt5 GUI uses a compact 2-column dark-themed window (`~820x680`, minimum `640x480`) built to sit cleanly beside RViz on one screen so you can watch point clouds, detections, or costmaps react while tuning:

1. **Left Sidebar:** Discovered ROS nodes (`[reload]` and `[dynrec]`), parameter group navigator, and `Open YAML...` (`Ctrl+O`) / `Refresh` (`F5`) actions.
2. **Right Parameter Workspace:** Real-time search box (`Ctrl+F`), collapsible group sections, typed parameter cards (sliders + high-precision spinboxes for `float`/`int`, toggle switches for `bool`, text fields for `str`), and `[read-only]` indicators for non-scalar entries.
3. **Live Push & Save:** Edits are debounced (~50 ms) and pushed immediately to ROS, showing a live status pill (`LIVE` / `ERROR`) and modified count badge. Click `Revert All` to restore baseline values, use `Save YAML` (`Ctrl+S`) to write back to the `.yaml` preserving `#` comments and key order, or `Save As...` to export a new `.yaml` snapshot.

## TUI Mode Controls

In TUI mode, if one `~reload_params` node with `~config_file` is found, it opens directly; otherwise an interactive node picker is shown (`↑`/`↓` select, `Enter` open, `R` refresh, `Esc`/`Q` cancel).

- `↑` / `↓`: Move selection
- `←` / `→`: Decrement / increment numeric value by step size, or toggle boolean
- `1` / `2` / `3` / `4`: Set step size (`0.001` / `0.01` / `0.1` / `1.0`, default `0.01`)
- `Enter`: Edit scalar value directly, or fold/unfold a group
- `Space`: Toggle boolean parameter or fold/unfold a group
- `R`: Revert all values to the `.yaml` baseline and reload the node
- `S`: Save tuned values back to `.yaml` (preserves `#` comments and key order)
- `N`: Switch to another discovered ROS node
- `Q`: Quit (prompts `[y/n/c]` to save if modified)

Nested YAML mappings are grouped by key path. Scalar types (`float`, `int`, `bool`, `str`) are editable; non-scalar entries (such as lists) are shown as `[ro]` (read-only).
