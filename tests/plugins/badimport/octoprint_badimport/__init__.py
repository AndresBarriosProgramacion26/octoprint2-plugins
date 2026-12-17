import octoprint.plugin
from octoprint.server import admin_permission
__plugin_name__ = "Bad import"
__plugin_pythoncompat__ = ">=3"
class P(octoprint.plugin.StartupPlugin):
    pass
__plugin_implementation__ = P()
