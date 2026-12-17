import octoprint.plugin
import RPi.GPIO as GPIO
__plugin_name__ = "GPIO"
__plugin_pythoncompat__ = ">=3"
class P(octoprint.plugin.StartupPlugin):
    def on_after_startup(self):
        GPIO.setmode(GPIO.BCM)
        GPIO.setup(17, GPIO.OUT)
        GPIO.output(17, GPIO.HIGH)
        assert GPIO.input(17) == 1
        self._printer.no_such_attribute  # proves that this line is reached
__plugin_implementation__ = P()
