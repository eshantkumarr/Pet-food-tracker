from machine import Pin, SoftSPI
from time import sleep_ms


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

    # ---- low-level register access ----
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

    # ---- chip setup ----
    def init(self):
        self._wreg(0x01, 0x0F)          # soft reset
        sleep_ms(50)
        self._wreg(0x2A, 0x8D)          # timer settings
        self._wreg(0x2B, 0x3E)
        self._wreg(0x2D, 30)
        self._wreg(0x2C, 0)
        self._wreg(0x15, 0x40)          # 100% ASK modulation
        self._wreg(0x11, 0x3D)          # CRC preset
        self.antenna_on()

    def antenna_on(self):
        if not (self._rreg(0x14) & 0x03):
            self._sflags(0x14, 0x03)

    # ---- communication with the card ----
    def _tocard(self, cmd, send):
        recv, bits, irq_en, wait_irq = [], 0, 0, 0
        stat = self.ERR
        if cmd == 0x0C:                 # transceive
            irq_en, wait_irq = 0x77, 0x30
        self._wreg(0x02, irq_en | 0x80)
        self._cflags(0x04, 0x80)
        self._sflags(0x0A, 0x80)        # flush FIFO
        self._wreg(0x01, 0x00)
        for c in send:
            self._wreg(0x09, c)
        self._wreg(0x01, cmd)
        if cmd == 0x0C:
            self._sflags(0x0D, 0x80)    # start send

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


# ================= Pin setup (your wiring) =================
# ================= Pin setup =================
# ================= Pin setup =================
spi = SoftSPI(baudrate=1_000_000, polarity=0, phase=0,
              sck=Pin(10), mosi=Pin(11), miso=Pin(12))
cs = Pin(13, Pin.OUT)

reader = MFRC522(spi, cs, rst=Pin(14))
reader._wreg(0x26, 0x40)   # gain that worked for your module

print("RC522 ready. Hold a card/tag near the reader...")

last_uid = None
misses = 0

while True:
    stat, _ = reader.request(reader.REQALL)   # wake cards even if already read
    if stat == reader.OK:
        stat, raw_uid = reader.anticoll()
        if stat == reader.OK:
            misses = 0
            uid = raw_uid[:4]
            if uid != last_uid:
                last_uid = uid
                print("Card detected!")
                print("UID:", " ".join("{:02X}".format(b) for b in uid))
                print("UID (decimal):", int("".join("{:02X}".format(b) for b in uid), 16))
    else:
        misses += 1
        if misses >= 5:        # card really gone, allow re-reading
            last_uid = None
    sleep_ms(100)
    