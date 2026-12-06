# README Rewrite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rewrite [README.md](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/README.md) into a short, neutral, standalone user guide explaining why `ROS1-TUI-Tunner` (`ros1_tui_tunner`) exists, what is required to adopt it in a ROS1 project, and how to use it.

**Architecture:** Replace the current project-specific `README.md` in-place with four concise sections backed directly by the package's existing Catkin metadata ([package.xml](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/package.xml)), CLI entrypoint ([scripts/tuner](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/scripts/tuner)), and TUI/backend modules ([tui_app.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tui_app.py), [ros_backend.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ros_backend.py), [tuner_state.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tuner_state.py)). All examples use generic placeholder names (`my_pkg`, `/my_node`, `my_node.yaml`).

**Architecture Diagram:**

```mermaid
graph TD
    subgraph "README.md Structure"
        A[1. Purpose & Overview] --> B[2. Prerequisites & Installation]
        B --> C[3. Node Setup / Opt-in Contract]
        C --> D[4. Usage & Controls]
    end
```

**Tech Stack:** Markdown, ROS1 (Catkin, `rospy`, `std_srvs/Trigger`), Python 3 (`curses`, `PyYAML`).

**Spec:** User request in conversation (no separate spec file).

## Global Constraints

- Explain clearly why this project exists, written in a neutral, matter-of-fact tone without promotional language.
- Do NOT mention any other projects, packages, nodes, launch files, or parameters from the local machine (specifically remove `lidar2d_detection`, `earthblock_detection`, `enable_skyblock`, and `enable_mustika_pole`; use generic placeholders like `my_pkg`, `/my_node`, and `my_node.yaml`).
- Explain clearly what a user must do to adopt and run this package (Catkin installation/dependencies and the ROS1 node contract: `~reload_params` service of type `std_srvs/Trigger` plus optional `~config_file` parameter).
- Explain clearly how to run and operate the TUI (auto-discovery mode, `--node`/`--config` flags, keyboard controls, and YAML save/revert behavior).
- Keep the README short, concise, and easy to follow as a quick-start guide (target ~70–100 lines, no deep architecture prose).
- Every CLI flag, ROS parameter/service name, step size, and keybinding documented must match [scripts/tuner](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/scripts/tuner), [tui_app.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tui_app.py), [ros_backend.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ros_backend.py), [tuner_state.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tuner_state.py), and [yaml_store.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/yaml_store.py).

## Review Focus

- **External project leakage:** Any leftover reference to `lidar2d_detection`, `earthblock_detection`, `enable_skyblock`, `enable_mustika_pole`, or other workspace-specific names -> grep verification must return zero matches.
- **Unverified CLI or keybinding drift:** Documenting wrong flags, step sizes, or keys -> must exactly match `--node`, `--config`, `~node`, `~config`, `0.001 / 0.01 / 0.1 / 1.0`, and keys `↑/↓`, `←/→`, `1–4`, `Enter`, `Space`, `R`, `S`, `N`, `Q`.
- **Missing adoption prerequisites:** Forgetting Catkin build/source steps, runtime packages (`python3-yaml`, `rospkg`, `rospy`, `rosservice`, `std_srvs`), or the `~reload_params` (`std_srvs/Trigger`) node requirement -> must include a numbered step-by-step setup section.
- **Overlong or promotional text:** Adding marketing claims or internal implementation details -> keep tone neutral and length concise.
- **Read-only/non-scalar confusion:** Failing to note that only scalar types (`float`, `int`, `bool`, `str`) are editable while non-scalars (such as lists) are read-only (`[ro]`) -> include a one-line note in the usage/YAML section.

---

### Task 1: Rewrite `README.md` as a Neutral Quick-Start Guide

**Files:**
- Modify: [README.md](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/README.md)

**Interfaces:**
- Consumes exact package metadata and behavior from:
  - [package.xml](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/package.xml): package `ros1_tui_tunner`, deps `rospy`, `std_srvs`, `python3-yaml`, `rospkg`, `rosservice`
  - [scripts/tuner](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/scripts/tuner) & [tui_app.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tui_app.py): `rosrun ros1_tui_tunner tuner`, `--node`, `--config`, `~node`, `~config`, picker keys (`↑/↓`, `Enter`, `R`, `Esc/Q`), tuner keys (`↑/↓`, `←/→`, `1/2/3/4`, `Enter`, `Space`, `R`, `S`, `N`, `Q`)
  - [ros_backend.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/ros_backend.py): discovers `*/reload_params` (`std_srvs/Trigger`) and optional `~config_file`
  - [tuner_state.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tuner_state.py) & [yaml_store.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/yaml_store.py): step sizes `0.001 / 0.01 / 0.1 / 1.0` (default `0.01`), scalar editing (`bool`, `int`, `float`, `str`), `[ro]` for non-scalars, comment- and order-preserving YAML save.
- Produces: standalone [README.md](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/README.md)

- [ ] **Step 1: Check baseline forbidden-term search and existing unit tests**

Run:
```bash
rg -n "lidar2d_detection|earthblock_detection|enable_skyblock|enable_mustika_pole" README.md
```
Expected: Matches on lines 12 and 28 in the old `README.md` (confirming what must be removed).

- [ ] **Step 2: Rewrite `README.md` with four neutral, concise sections**

Overwrite [README.md](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/README.md) with the following exact structure and factual details (in English, matching the repository's existing language and package metadata):

1. **Title & Purpose (`# ROS1-TUI-Tunner (\`ros1_tui_tunner\`)`)**:
   - Neutral 2–3 sentence statement of why this project exists: a terminal-based (`curses`) parameter tuner for ROS1 nodes that lets users adjust scalar parameters in real time over the ROS Parameter Server, trigger a node reload, and save tuned values back to `.yaml` files while preserving `#` comments and key order. Built with Python's standard `curses` library and `PyYAML` (no extra `pip` packages or GUI/X11 required), making it suitable for both local `rosbag` workflows and headless SSH sessions.
2. **Prerequisites & Setup (`## Setup`)**:
   - Runtime/build dependencies from [package.xml](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/package.xml): ROS1 (`rospy`, `std_srvs`, `rospkg`, `rosservice`) and `python3-yaml`.
   - Clone into a Catkin workspace `src/` directory, build with `catkin_make` (or `catkin build`), and source `devel/setup.bash`.
3. **Preparing Your ROS1 Node (`## Preparing a Target Node`)**:
   - Step 1 (Required): Load parameters into the node's private namespace and advertise a private service `~reload_params` (`std_srvs/Trigger`) that re-reads parameters from the node's private namespace (`ros::NodeHandle("~")` or `rospy` private params) and returns `success=True`.
   - Step 2 (Optional, for zero-flag auto-discovery): Set `~config_file` to the path of the node's `.yaml` file in its `.launch` file using generic placeholders (`$(find my_pkg)/config/my_node.yaml`). Note that without `~config_file`, the node is still discovered and the tuner prompts for the `.yaml` path interactively (or accepts `--config`).
4. **Usage & Controls (`## Usage` and `### Controls`)**:
   - Auto-discovery run: `rosrun ros1_tui_tunner tuner` (opens directly if one node with `~config_file` is found, or shows the node picker).
   - Direct target run using generic placeholders: `rosrun ros1_tui_tunner tuner --node /my_node --config /path/to/my_node.yaml` (and mention `--node` alone works when `~config_file` is set).
   - Concise keybinding list matching [tui_app.py](file:///home/thxncdzch/Documents/iRAP/tpa_test_2027_ws/src/ROS1-TUI-Tunner/src/ros1_tui_tunner/tui_app.py) (`↑`/`↓`, `←`/`→`, `1`/`2`/`3`/`4`, `Enter`, `Space`, `R`, `S`, `N`, `Q`) plus a 1-sentence note on YAML behavior: nested mappings are grouped by path, `bool`/`int`/`float`/`str` values are editable, and non-scalar entries (such as lists) are displayed as read-only (`[ro]`).

- [ ] **Step 3: Verify no external project references remain and review final README**

Run:
```bash
! rg -ni "lidar2d|earthblock|skyblock|mustika|irap|tpa_test" README.md
wc -l README.md
```
Expected: First command exits `0` (zero matches); line count is concise (~70–100 lines).

- [ ] **Step 4: Run the repository's existing test suite as a sanity check**

Run:
```bash
pytest -q
```
Expected: All existing tests pass (0 failures).

- [ ] **Step 5: Commit the updated `README.md`**

```bash
git add README.md
git commit -m "docs: rewrite README as a neutral standalone user guide"
```
