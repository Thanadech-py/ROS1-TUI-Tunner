# ROS1-TUI-Tunner (`ros1_tui_tunner`)

Universal ROS1 Terminal UI (`curses`) parameter tuner backed by `.yaml` config files and `~reload_params` (`std_srvs/Trigger`) services.

Designed for both **offline `rosbag` + RViz tuning** and **emergency live tuning over LAN + SSH** with zero third-party `pip` dependencies (uses Python standard library `curses` and `PyYAML`).

## Usage

### 1. Offline Tuning with `rosbag` + RViz

```bash
roslaunch lidar2d_detection detection.launch enable_skyblock:=false enable_mustika_pole:=false
rosbag play --loop your_raw_scan.bag
rosrun ros1_tui_tunner tuner
```

### 2. Live / Emergency Tuning over LAN + SSH

SSH into the robot and run:

```bash
rosrun ros1_tui_tunner tuner
```

Or target a specific node/config directly:

```bash
rosrun ros1_tui_tunner tuner --node /earthblock_detection --config $(rospack find lidar2d_detection)/config/earthblock_detection.yaml
```

### Controls

- `↑` / `↓`: Move selection
- `←` / `→`: Decrement / increment selected parameter by active step
- `1` / `2` / `3` / `4`: Set step size (`0.001` / `0.01` / `0.1` / `1.0`)
- `Enter`: Edit numeric/string value directly (or fold/unfold group)
- `Space`: Toggle boolean or fold/unfold group
- `R`: Revert all values back to the `.yaml` file and reload the node
- `S`: Save tuned values back to `.yaml` (preserves `#` comments and key order)
- `N`: Switch to another discovered ROS node
- `Q`: Quit (prompts to save if modified)

## Universal Node Contract (How Future Nodes Opt In)

Any ROS1 node can use `ros1_tui_tunner` (`ROS1-TUI-Tunner`) by following two conventions:

1. Advertise a private service `~reload_params` of type `std_srvs/Trigger` that re-reads parameters from the node's private `ros::NodeHandle("~")` (or `rospy` private namespace).
2. *(Optional, enables zero-flag discovery)* Set `~config_file` in your `.launch` file to the absolute path of the node's `.yaml` config file:

```xml
<rosparam command="load" file="$(find my_pkg)/config/my_node.yaml"/>
<param name="config_file" value="$(find my_pkg)/config/my_node.yaml"/>
```
