from setuptools import setup
setup(name="Fake-badimport", version="1.0", packages=["octoprint_badimport"], entry_points={"octoprint.plugin": ["badimport = octoprint_badimport"]})
