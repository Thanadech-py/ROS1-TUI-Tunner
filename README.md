# ROS1-TUI-Tunner (`ros1_tui_tunner`)

A lightweight terminal UI (`curses`) parameter tuner for ROS1 nodes. It was built to make tuning `.yaml`-backed node parameters fast and practical from any terminal—whether running locally alongside `rosbag` playback or remotely over SSH—without requiring a GUI/X11 session or extra `pip` packages (uses Python's standard library `curses` and `PyYAML`).

When you adjust a value, the tuner writes it to the ROS Parameter Server, calls the target node's `~reload_params` service (`std_srvs/Trigger`), and lets you save the tuned values back to the `.yaml` file while preserving `#` comments and key order.

## Setup

Requires ROS1 (`rospy`, `std_srvs`, `rospkg`, `rosservice`) and `python3-yaml`.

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

Any ROS1 node can be tuned by following two conventions:

1. **Expose `~reload_params` (Required):** Load the node's `.yaml` parameters into its private namespace and advertise a private service `~reload_params` of type `std_srvs/Trigger` that re-reads parameters from the private namespace (`ros::NodeHandle("~")` in C++ or `rospy.get_param("~...")` in Python) and returns `success=True`.
2. **Set `~config_file` (Optional, for zero-flag discovery):** Set `~config_file` to the node's `.yaml` path in your `.launch` file:
   ```xml
   <node pkg="my_pkg" type="my_node" name="my_node" output="screen">
     <rosparam command="load" file="$(find my_pkg)/config/my_node.yaml"/>
     <param name="config_file" value="$(find my_pkg)/config/my_node.yaml"/>
   </node>
   ```
   If `~config_file` is omitted, the node is still discovered and you will be prompted for the `.yaml` path (or you can pass `--config`).

## Usage

Start your ROS master and target node (live or with `rosbag play --loop <file.bag>`), then launch the tuner:

```bash
# Auto-discover nodes advertising */reload_params
rosrun ros1_tui_tunner tuner
```

If one node with `~config_file` is found, it opens directly; otherwise an interactive node picker is shown (`↑`/`↓` select, `Enter` open, `R` refresh, `Esc`/`Q` cancel).

You can also target a specific node directly via CLI flags (or ROS private params `~node` / `~config`):

```bash
rosrun ros1_tui_tunner tuner --node /my_node --config /path/to/my_node.yaml
```

*(If `~config_file` is already set on `/my_node`, `--node /my_node` alone is enough.)*

### Controls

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
