"""Stand-in for RPi.GPIO: every pin exists and nothing happens.

The probe runs on machines without pins. Without this, every plugin that uses
them fails on both versions and the comparison says nothing.
"""
VERSION = "0.7.1"
RPI_INFO = {"P1_REVISION": 3, "REVISION": "c03111", "TYPE": "Pi 4 Model B", "MANUFACTURER": "Sony UK",
            "PROCESSOR": "BCM2711", "RAM": "4G"}
RPI_REVISION = 3
BOARD, BCM, UNKNOWN, SERIAL, SPI, I2C, HARD_PWM = 10, 11, -1, 40, 41, 42, 43
LOW, HIGH, OUT, IN = 0, 1, 0, 1
PUD_OFF, PUD_DOWN, PUD_UP = 20, 21, 22
RISING, FALLING, BOTH = 31, 32, 33
_mode = None
_out = {}


def setwarnings(flag):
    pass


def setmode(mode):
    global _mode
    if _mode not in (None, mode):
        raise ValueError("A different mode has already been set!")
    _mode = mode


def getmode():
    return _mode


def _pins(channel):
    return list(channel) if isinstance(channel, (list, tuple)) else [channel]


def setup(channel, direction, pull_up_down=PUD_OFF, initial=LOW):
    for c in _pins(channel):
        _out[c] = HIGH if direction == IN and pull_up_down == PUD_UP else (initial if direction == OUT else LOW)


def output(channel, value):
    pins = _pins(channel)
    values = value if isinstance(value, (list, tuple)) else [value] * len(pins)
    _out.update(zip(pins, values))


def input(channel):
    return int(_out.get(channel, LOW))


def cleanup(channel=None):
    global _mode
    if channel is None:
        _out.clear()
        _mode = None
    else:
        for c in _pins(channel):
            _out.pop(c, None)


def gpio_function(channel):
    return IN


def add_event_detect(channel, edge, callback=None, bouncetime=None):
    pass


def add_event_callback(channel, callback, bouncetime=None):
    pass


def remove_event_detect(channel):
    pass


def event_detected(channel):
    return False


def wait_for_edge(channel, edge, bouncetime=None, timeout=None):
    import time
    time.sleep(timeout / 1000 if timeout else 3600)


class PWM:
    def __init__(self, channel, frequency):
        pass

    def start(self, dutycycle):
        pass

    ChangeDutyCycle = ChangeFrequency = start

    def stop(self):
        pass
