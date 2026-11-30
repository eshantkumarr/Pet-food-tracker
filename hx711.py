from machine import Pin
import time


class HX711:

    def __init__(self, dout=10, pd_sck=11, gain=128):

        self.DOUT = Pin(dout, Pin.IN)
        self.PD_SCK = Pin(pd_sck, Pin.OUT)

        self.PD_SCK.value(0)

        self.GAIN = 1

        self.set_gain(gain)

    def set_gain(self, gain):

        if gain == 128:
            self.GAIN = 1

        elif gain == 64:
            self.GAIN = 3

        elif gain == 32:
            self.GAIN = 2

        else:
            raise ValueError("Invalid HX711 gain")

    def is_ready(self):
        return self.DOUT.value() == 0

    def read(self):

        timeout = time.ticks_ms()

        while not self.is_ready():

            if time.ticks_diff(
                time.ticks_ms(), timeout
            ) > 1000:

                raise TimeoutError("HX711 not ready")

            time.sleep_ms(1)

        value = 0

        for _ in range(24):

            self.PD_SCK.value(1)

            value = (value << 1) | self.DOUT.value()

            self.PD_SCK.value(0)

        # Select gain/channel for next conversion
        for _ in range(self.GAIN):
            self.PD_SCK.value(1)
            self.PD_SCK.value(0)

        # Convert 24-bit signed value
        if value & 0x800000:
            value -= 0x1000000

        return value

    def read_average(self, times=10):

        total = 0

        for _ in range(times):
            total += self.read()

        return total / times

    def tare(self, times=10):

        self.OFFSET = self.read_average(times)

    def set_scale(self, scale):

        self.SCALE = scale

    def get_units(self, times=5):

        raw = self.read_average(times)

        return (raw - self.OFFSET) / self.SCALE
