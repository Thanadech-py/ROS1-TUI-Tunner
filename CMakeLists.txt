cmake_minimum_required(VERSION 3.0.2)
project(yaml_param_tuner)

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
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)
