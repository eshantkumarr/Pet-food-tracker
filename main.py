from machine import Pin, SoftI2C
from ssd1306 import SSD1306_I2C
import time

# ---------- OLED: SDA = GP8, SCK/SCL = GP9 (software I2C) ----------
i2c = SoftI2C(sda=Pin(8), scl=Pin(9), freq=50000)
oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)

# ---------- HX711: DT = GP10, SCK = GP11 ----------
dt = Pin(10, Pin.IN)
sck = Pin(11, Pin.OUT, value=0)

SCALE = 190   # raw units per gram. Make it NEGATIVE (-190) if weight goes down when you add weight


def read_raw():
    t = time.ticks_ms()
    while dt.value() == 1:
        if time.ticks_diff(time.ticks_ms(), t) > 1000:
            raise OSError("HX711 not responding")
        time.sleep_ms(1)
    val = 0
    for _ in range(24):
        sck(1)
        sck(0)
        val = (val << 1) | dt.value()
    sck(1)          # 25th pulse = channel A, gain 128
    sck(0)
    if val & 0x800000:
        val -= 0x1000000
    return val


def read_avg(n):
    return sum(read_raw() for _ in range(n)) / n


def show(l1, l2=""):
    oled.fill(0)
    oled.text(l1, 5, 20)
    oled.text(l2, 5, 36)
    oled.show()


show("Taring...", "Keep scale empty")
time.sleep(2)
offset = read_avg(20)
print("Tare done, offset =", offset)

while True:
    try:
        raw = read_avg(5)
        grams = (raw - offset) / SCALE
        kg = grams / 1000
        print("raw: {:.0f}  weight: {:.1f} g ({:.3f} kg)".format(raw, grams, kg))

        oled.fill(0)
        oled.text("DIGITAL SCALE", 15, 2)
        oled.hline(0, 15, 128, 1)
        oled.text("LIVE WEIGHT:", 5, 25)
        oled.text("{:.3f} kg".format(kg), 15, 42)
        oled.hline(0, 58, 128, 1)
        oled.show()
    except Exception as e:
        print("Sensor Error:", e)
        show("SENSOR ERROR")
    time.sleep_ms(300)

# from mfrc522 import MFRC522
# from time import sleep

# rfid = MFRC522(
#     sck=10,
#     mosi=11,
#     miso=12,
#     rst=14,
#     cs=13,
#     baudrate=100000,
#     spi_id=1
# )

# print("RFID Reader Ready")
# print("Scan your white card")

# while True:

#     status, bits = rfid.request(rfid.REQIDL)

#     if status == rfid.OK:

#         print("CARD DETECTED!")

#         status, uid = rfid.anticoll(
#             rfid.PICC_ANTICOLL1
#         )

#         if status == rfid.OK:
#             print("UID:", ":".join(
#                 "{:02X}".format(x) for x in uid[:4]
#             ))
#         else:
#             print("UID FAILED:", status)

#         sleep(1)

#     sleep(0.1)