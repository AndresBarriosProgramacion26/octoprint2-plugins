import octoprint.plugin
__plugin_name__ = "Bad print"
__plugin_pythoncompat__ = ">=3"
class P(octoprint.plugin.EventHandlerPlugin):
    def on_event(self, event, payload):
        if event == "PrintStarted":
            self._logger.info(len(self._user_manager.getAllUsers()))
__plugin_implementation__ = P()
