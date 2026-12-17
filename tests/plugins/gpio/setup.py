from setuptools import setup
setup(name="Fake-gpio", version="1.0", packages=["octoprint_gpio"], entry_points={"octoprint.plugin": ["gpio = octoprint_gpio"]})
