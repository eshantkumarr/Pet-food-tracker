from machine import Pin, SoftI2C, SoftSPI
from ssd1306 import SSD1306_I2C
from time import sleep_ms
import time


# ================= RFID DRIVER (RC522) - no need to edit this part =================
class MFRC522:
    OK, NOTAGERR, ERR = 0, 1, 2
    REQIDL, REQALL = 0x26, 0x52

    def __init__(self, spi, cs, rst=None):
        self.spi = spi
        self.cs = cs
        self.cs.init(Pin.OUT, value=1)
        if rst is not None:
            rst.init(Pin.OUT, value=0)
            sleep_ms(50)
            rst.value(1)
            sleep_ms(50)
        self.init()

    def _wreg(self, reg, val):
        self.cs(0)
        self.spi.write(bytearray([(reg << 1) & 0x7E, val & 0xFF]))
        self.cs(1)

    def _rreg(self, reg):
        self.cs(0)
        self.spi.write(bytearray([((reg << 1) & 0x7E) | 0x80]))
        val = self.spi.read(1)
        self.cs(1)
        return val[0]

    def _sflags(self, reg, mask):
        self._wreg(reg, self._rreg(reg) | mask)

    def _cflags(self, reg, mask):
        self._wreg(reg, self._rreg(reg) & (~mask & 0xFF))

    def init(self):
        self._wreg(0x01, 0x0F)
        sleep_ms(50)
        self._wreg(0x2A, 0x8D)
        self._wreg(0x2B, 0x3E)
        self._wreg(0x2D, 30)
        self._wreg(0x2C, 0)
        self._wreg(0x15, 0x40)
        self._wreg(0x11, 0x3D)
        self.antenna_on()

    def antenna_on(self):
        if not (self._rreg(0x14) & 0x03):
            self._sflags(0x14, 0x03)

    def _tocard(self, cmd, send):
        recv, bits, irq_en, wait_irq = [], 0, 0, 0
        stat = self.ERR
        if cmd == 0x0C:
            irq_en, wait_irq = 0x77, 0x30
        self._wreg(0x02, irq_en | 0x80)
        self._cflags(0x04, 0x80)
        self._sflags(0x0A, 0x80)
        self._wreg(0x01, 0x00)
        for c in send:
            self._wreg(0x09, c)
        self._wreg(0x01, cmd)
        if cmd == 0x0C:
            self._sflags(0x0D, 0x80)

        i = 2000
        while True:
            n = self._rreg(0x04)
            i -= 1
            if i == 0 or (n & 0x01) or (n & wait_irq):
                break
        self._cflags(0x0D, 0x80)

        if i:
            if (self._rreg(0x06) & 0x1B) == 0x00:
                stat = self.OK
                if n & irq_en & 0x01:
                    stat = self.NOTAGERR
                elif cmd == 0x0C:
                    n = self._rreg(0x0A)
                    lbits = self._rreg(0x0C) & 0x07
                    bits = (n - 1) * 8 + lbits if lbits else n * 8
                    n = max(1, min(n, 16))
                    for _ in range(n):
                        recv.append(self._rreg(0x09))
            else:
                stat = self.ERR
        return stat, recv, bits

    def request(self, mode=0x26):
        self._wreg(0x0D, 0x07)
        stat, recv, bits = self._tocard(0x0C, [mode])
        if stat != self.OK or bits != 0x10:
            stat = self.ERR
        return stat, bits

    def anticoll(self):
        self._wreg(0x0D, 0x00)
        stat, recv, bits = self._tocard(0x0C, [0x93, 0x20])
        if stat == self.OK:
            if len(recv) == 5:
                chk = 0
                for i in range(4):
                    chk ^= recv[i]
                if chk != recv[4]:
                    stat = self.ERR
            else:
                stat = self.ERR
        return stat, recv


# ================= SETTINGS (you can change these) =================
SCALE = 466.49                      # raw units per gram 
EAT_PERCENT = 50                    # cat is "fed" when bowl drops to this % of start weight
FED_WAIT_SECONDS = 8 * 60 * 60      # 8 hours (use 60 while testing)
GIVE_UP_SECONDS = 30 * 60           # stop tracking if not eaten after 30 minutes
MIN_START_GRAMS = 10                # less than this = bowl treated as empty
COLLISIONS_NEEDED = 4               # collisions in a row before "two cats" is reported
TWO_CAT_WINDOW = 3                  # both tags seen within this many seconds = two cats
RFID_GAIN = 0x20                    # receiver gain that worked for the new RC522
LEARN_TAGS = True                   # True = scan the two tags at start-up (no typing IDs)

# ================= THE CATS (one dictionary each) =================
# if LEARN_TAGS is False, type the real tag IDs here
cat1 = {"name": "Cat 1", "tag": "036D1F2D", "been_fed": False, "fed_time": 0, "last_seen": None}
cat2 = {"name": "Cat 2", "tag": "D7FA0003", "been_fed": False, "fed_time": 0, "last_seen": None}

cats = [cat1, cat2]

# ================= HARDWARE SETUP =================
# OLED: SDA = GP8, SCK = GP9 (if it fails, the program prints to the terminal instead)
oled = None
try:
    i2c = SoftI2C(sda=Pin(8), scl=Pin(9), freq=50000)
    oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)
except Exception as e:
    print("OLED not working:", e)

# HX711: DT = GP20, SCK = GP21
dt = Pin(20, Pin.IN)
sck = Pin(21, Pin.OUT, value=0)

# RC522: SCK = GP2, MOSI = GP3, MISO = GP4, SDA(CS) = GP5, RST = GP6
spi = SoftSPI(baudrate=1_000_000, polarity=0, phase=0,
              sck=Pin(2), mosi=Pin(3), miso=Pin(4))
reader = MFRC522(spi, Pin(5, Pin.OUT), rst=Pin(6))
reader._wreg(0x26, RFID_GAIN)


# ================= VARIABLES THE PROGRAM REMEMBERS =================
zero = 0                 # empty-bowl reading (set at start-up)
state = "waiting"        # "waiting" for a cat, or "tracking" a cat eating
current_cat = cat1       # the cat dictionary being tracked
start_weight = 0         # bowl weight (grams) when the cat was scanned
track_start = 0          # time when tracking started
collision_count = 0      # how many collisions in a row


# ================= HELPER FUNCTIONS =================
def show(l1, l2="", l3="", l4=""):
    # writes up to 4 lines on the OLED (16 letters fit on one line)
    if oled is None:
        print(l1, "|", l2, "|", l3, "|", l4)    # no OLED: print to the terminal
        return
    oled.fill(0)
    oled.text(l1, 0, 0)
    oled.text(l2, 0, 16)
    oled.text(l3, 0, 32)
    oled.text(l4, 0, 48)
    oled.show()


def read_raw():
    # one raw reading from the HX711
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
    # average of n raw readings (smoother)
    total = 0
    for _ in range(n):
        total = total + read_raw()
    return total / n


def get_grams(n):
    # weight in grams (always positive)
    return abs(read_avg(n) - zero) / SCALE


def weight_text(grams):
    return "Weight:" + str(int(grams)) + " g"


def show_message(l3, l4, seconds):
    # shows a message for a few seconds, but keeps updating the weight on top
    end = time.time() + seconds
    while time.time() < end:
        grams = get_grams(2)
        show(weight_text(grams), "", l3, l4)


def read_tag():
    # tries up to 3 times; returns a clean ID if any try works
    collided = False
    for attempt in range(3):
        stat, _ = reader.request(reader.REQALL)
        if stat != reader.OK:
            if reader._rreg(0x06) & 0x08:       # collision bit in the error register
                collided = True
            continue

        stat, raw_uid = reader.anticoll()
        if stat == reader.OK:
            uid = ""
            for b in raw_uid[:4]:
                uid = uid + "{:02X}".format(b)
            return uid
        if reader._rreg(0x06) & 0x08:
            collided = True

    if collided:
        return "COLLISION"
    return None


def learn_tag(cat_name, not_this_uid):
    # waits until a tag is held on the reader and returns its real ID
    while True:
        show("Hold the tag of", cat_name, "on the reader")
        uid = read_tag()
        if uid is not None and uid != "COLLISION":
            if uid != not_this_uid:
                return uid
        sleep_ms(100)


def find_cat(uid):
    # goes through the cats and returns the dictionary with this tag (or None)
    for c in cats:
        if c["tag"] == uid:
            return c
    return None


def mark_fed(cat):
    cat["been_fed"] = True
    cat["fed_time"] = time.time()


def update_fed(cat):
    # after 8 hours the cat is hungry again, so been_fed goes back to False
    if cat["been_fed"] == True:
        if time.time() - cat["fed_time"] >= FED_WAIT_SECONDS:
            cat["been_fed"] = False


def note_seen(cat):
    # remember when this cat's tag was last read
    cat["last_seen"] = time.time()


def clear_seen():
    for c in cats:
        c["last_seen"] = None


def two_cats_here():
    # True if BOTH cats' tags were read within the last few seconds
    now = time.time()
    count = 0
    for c in cats:
        if c["last_seen"] is not None:
            if now - c["last_seen"] <= TWO_CAT_WINDOW:
                count = count + 1
    return count >= 2


# ================= START UP: LEARN THE TAGS =================
if LEARN_TAGS:
    cat1["tag"] = learn_tag(cat1["name"], "")
    print(cat1["name"], "tag is", cat1["tag"])
    show(cat1["name"] + " saved", cat1["tag"], "Remove the tag")
    time.sleep(3)

    cat2["tag"] = learn_tag(cat2["name"], cat1["tag"])
    print(cat2["name"], "tag is", cat2["tag"])
    show(cat2["name"] + " saved", cat2["tag"], "Remove the tag")
    time.sleep(3)

# ================= START UP: ZERO THE SCALE =================
show("Put the EMPTY", "bowl on the", "scale. Zeroing", "in 3 seconds")
time.sleep(3)
zero = read_avg(20)
print("Zero point:", zero)

# ================= MAIN LOOP =================
while True:
    try:
        # ---------- STATE 1: waiting for a cat to scan its tag ----------
        if state == "waiting":
            grams = get_grams(3)
            show(weight_text(grams), "", "Scan cat tag", "to start")

            uid = read_tag()
            cat = None

            if uid is not None:
                print("read_tag gave:", uid)

            if uid == "COLLISION":
                collision_count = collision_count + 1
            else:
                collision_count = 0
                if uid is not None:
                    cat = find_cat(uid)
                    if cat is not None:
                        note_seen(cat)        # remember we saw this cat

            # two cats = collisions in a row, OR both tags seen within a few seconds
            if collision_count >= COLLISIONS_NEEDED or two_cats_here():
                collision_count = 0
                clear_seen()
                print("Two cats detected")
                show_message("2 cats detected", "at the same time", 3)

            elif cat is not None:
                print("Tag scanned:", cat["name"])
                update_fed(cat)               # has 8 hours passed since last feed?

                if cat["been_fed"] == True:
                    show_message(cat["name"] + " has been", "fed before!", 3)
                elif grams < MIN_START_GRAMS:
                    show_message("Bowl is empty!", "Fill, scan again", 3)
                else:
                    start_weight = get_grams(5)
                    current_cat = cat
                    track_start = time.time()
                    collision_count = 0
                    state = "tracking"
                    print("Start weight:", start_weight)
                    show_message(cat["name"], "Eating started", 2)

        # ---------- STATE 2: tracking food while the cat eats ----------
        elif state == "tracking":
            grams = get_grams(3)
            percent = int(grams * 100 / start_weight)
            print(current_cat["name"], "bowl at", percent, "%")
            show(weight_text(grams), current_cat["name"] + " eating",
                 "Bowl: " + str(percent) + "%", "Fed at " + str(EAT_PERCENT) + "%")

            # keep looking for a second cat while tracking
            second_cat = False
            uid = read_tag()

            if uid == "COLLISION":
                collision_count = collision_count + 1
            else:
                collision_count = 0

            if collision_count >= COLLISIONS_NEEDED:
                second_cat = True                 # two tags answering at once
            elif uid is not None and uid != "COLLISION":
                other = find_cat(uid)
                if other is not None:
                    if other["tag"] != current_cat["tag"]:
                        second_cat = True         # a different cat's tag

            if second_cat:
                collision_count = 0
                clear_seen()
                print("Two cats are here, tracking stopped")
                show_message("Two cats are", "here! Stopped", 4)
                state = "waiting"
            elif percent <= EAT_PERCENT:
                mark_fed(current_cat)             # sets been_fed to True
                print(current_cat["name"], "is fed")
                show_message(current_cat["name"] + " is FED!", "Good cat!", 4)
                state = "waiting"
            elif time.time() - track_start > GIVE_UP_SECONDS:
                show_message("Timed out", "Not fed", 3)
                state = "waiting"

    except Exception as e:
        print("Error:", e)
        show("ERROR", str(e))
        time.sleep(2)