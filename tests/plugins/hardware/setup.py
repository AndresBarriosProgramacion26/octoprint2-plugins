from setuptools import setup
setup(name="Fake-hardware", version="1.0", packages=["octoprint_hardware"], entry_points={"octoprint.plugin": ["hardware = octoprint_hardware"]})
