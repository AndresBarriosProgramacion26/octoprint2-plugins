import octoprint.plugin
__plugin_name__ = "Good"
__plugin_pythoncompat__ = ">=3"
class P(octoprint.plugin.StartupPlugin):
    def on_after_startup(self):
        self._logger.info("hi")
__plugin_implementation__ = P()
