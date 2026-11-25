
from machine import Pin, I2C, SoftI2C
from ssd1306 import SSD1306_I2C
import time

i2c = SoftI2C(sda=Pin(8), scl=Pin(9), freq=50000)
oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)

lyrics = [
    "Tera Hone Laga Hoon...",
    "Atif Aslam",
    "",
    "Dil kahe kahaniyan",
    "pehli dafa",
    "armaano mein rawaniya",
    "pehli dafa....",
    "",
    "bangaya begana mein hosh se"
]

while True:

    for line in lyrics:

        oled.fill(0)

        oled.text("NOW PLAYING", 20, 2)
        oled.hline(0, 13, 128, 1)

        oled.text("PEHLI DAFA", 20, 23)

        oled.hline(0, 38, 128, 1)
        oled.text(line, 5, 47)

        oled.show()
        time.sleep(4)
