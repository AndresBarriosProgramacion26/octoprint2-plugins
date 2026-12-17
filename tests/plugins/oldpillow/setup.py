from setuptools import setup
setup(name="Fake-oldpillow", version="1.0", packages=["octoprint_oldpillow"], install_requires=["OctoPrint", "pillow>=9.3,<11", "file-read-backwards"],
      entry_points={"octoprint.plugin": ["oldpillow = octoprint_oldpillow"]})
