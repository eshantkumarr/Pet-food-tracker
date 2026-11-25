from machine import Pin, SoftI2C
from ssd1306 import SSD1306_I2C
import time

i2c = SoftI2C(sda=Pin(8), scl=Pin(9), freq=50000)
oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)

oled.fill(0)
oled.text("OLED WORKS", 20, 10)
oled.text("Hello!", 40, 30)
oled.show()
oled.poweroff()   # off
# oled.poweron()