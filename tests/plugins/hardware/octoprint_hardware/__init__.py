import octoprint.plugin
__plugin_name__ = "Hardware"
__plugin_pythoncompat__ = ">=3"
class P(octoprint.plugin.StartupPlugin):
    def on_after_startup(self):
        open("/dev/no-such-device")
__plugin_implementation__ = P()
