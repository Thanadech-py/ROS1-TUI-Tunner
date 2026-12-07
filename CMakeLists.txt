cmake_minimum_required(VERSION 3.0.2)
project(ros1_tui_tunner)

find_package(catkin REQUIRED COMPONENTS
  rospy
  std_srvs
)

catkin_python_setup()

catkin_package(
  CATKIN_DEPENDS rospy std_srvs
)

catkin_install_python(PROGRAMS
  scripts/tuner
  scripts/tuner_gui
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)
