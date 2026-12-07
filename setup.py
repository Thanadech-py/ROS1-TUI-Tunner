from distutils.core import setup
from catkin_pkg.python_setup import generate_distutils_setup

d = generate_distutils_setup(
    packages=["ros1_tui_tunner", "ros1_tui_tunner.ui"],
    package_dir={"": "src"},
)

setup(**d)
