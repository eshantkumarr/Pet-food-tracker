from machine import Pin, SoftI2C
from ssd1306 import SSD1306_I2C
import time

# ================= SETTINGS =================
KNOWN_WEIGHT_G = 206     # the weight you will place on the scale (in grams)

# ================= HARDWARE =================
# OLED: SDA = GP8, SCK = GP9
i2c = SoftI2C(sda=Pin(8), scl=Pin(9), freq=50000)
oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)

# HX711: DT = GP20, SCK = GP21
dt = Pin(20, Pin.IN)
sck = Pin(21, Pin.OUT, value=0)


def show(l1, l2="", l3="", l4=""):
    oled.fill(0)
    oled.text(l1, 0, 0)
    oled.text(l2, 0, 16)
    oled.text(l3, 0, 32)
    oled.text(l4, 0, 48)
    oled.show()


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
    sck(1)
    sck(0)
    if val & 0x800000:
        val -= 0x1000000
    return val


def read_avg(n):
    total = 0
    for _ in range(n):
        total = total + read_raw()
    return total / n


def countdown(line1, line2, seconds):
    # shows a message with a countdown on the OLED and in the terminal
    for i in range(seconds, 0, -1):
        print(line1, line2, i)
        show(line1, line2, "in " + str(i) + " sec")
        time.sleep(1)


# ================= STEP 1: EMPTY BOWL =================
countdown("Bowl on scale", "but EMPTY", 5)
show("Reading empty...", "Dont touch it")
zero = read_avg(30)
print("Empty reading:", zero)

# ================= STEP 2: KNOWN WEIGHT =================
countdown("Put " + str(KNOWN_WEIGHT_G) + " g on", "the scale", 10)
show("Reading weight...", "Keep it still")
time.sleep(2)
loaded = read_avg(30)
print("Loaded reading:", loaded)

# ================= STEP 3: WORK OUT SCALE =================
difference = abs(loaded - zero)

if difference < 1000:
    print("PROBLEM: almost no change between empty and loaded.")
    print("The load cell is not giving a signal. Check the red/black/white/green wires.")
    show("NO SIGNAL", "Check load cell", "wires")
else:
    scale = difference / KNOWN_WEIGHT_G
    print("=====================================")
    print("SCALE =", round(scale, 2))
    print("Put this in main.py:  SCALE =", round(scale, 2))
    print("=====================================")
    show("SCALE =", str(round(scale, 2)), "Put in main.py")
    time.sleep(5)

    # ================= STEP 4: LIVE CHECK =================
    print("Live check: weight shown should match what is on the scale")
    while True:
        try:
            grams = abs(read_avg(5) - zero) / scale
            print("Weight:", round(grams, 1), "g")
            show("LIVE CHECK", "Weight:", str(round(grams, 1)) + " g")
        except Exception as e:
            print("Error:", e)
            show("ERROR", str(e))
        time.sleep_ms(300)