from setuptools import setup
setup(name="Fake-badprint", version="1.0", packages=["octoprint_badprint"], entry_points={"octoprint.plugin": ["badprint = octoprint_badprint"]})
