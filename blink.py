from machine import Pin, SoftSPI
from time import sleep_ms

# ---- change these if your wires moved (GP numbers, not physical pin numbers) ----
SCK_PIN = 2
MOSI_PIN = 3
MISO_PIN = 4
CS_PIN = 5
RST_PIN = 6

spi = SoftSPI(baudrate=100_000, polarity=0, phase=0,
              sck=Pin(SCK_PIN), mosi=Pin(MOSI_PIN), miso=Pin(MISO_PIN))
cs = Pin(CS_PIN, Pin.OUT, value=1)
rst = Pin(RST_PIN, Pin.OUT)


def rreg(reg):
    cs(0)
    spi.write(bytearray([((reg << 1) & 0x7E) | 0x80]))
    v = spi.read(1)
    cs(1)
    return v[0]


def wreg(reg, val):
    cs(0)
    spi.write(bytearray([(reg << 1) & 0x7E, val & 0xFF]))
    cs(1)


print("=== RC522 wiring test ===")

# Step 1: reset the chip with the RST wire, then read its version
rst.value(0)
sleep_ms(50)
rst.value(1)
sleep_ms(100)

version = rreg(0x37)
print("1) VersionReg:", hex(version), "(your module gave 0x82 before)")
if version in (0x00, 0xFF):
    print("   FAIL: the chip is not answering. Check SCK, MISO, CS, RST, 3.3V, GND.")
else:
    print("   OK: the chip answers")

# Step 2: write a value and read it back (tests the MOSI wire)
wreg(0x2A, 0x8D)
back = rreg(0x2A)
print("2) Write 0x8D, read back:", hex(back))
if back == 0x8D:
    print("   OK: MOSI and MISO both work")
else:
    print("   FAIL: MOSI wire is probably wrong (the read worked but the write did not)")

# Step 3: is the antenna switched on?
wreg(0x14, rreg(0x14) | 0x03)
tx = rreg(0x14)
print("3) TxControl:", hex(tx), "(last two bits should be 1, e.g. 0x83)")
if tx & 0x03 == 0x03:
    print("   OK: antenna is on")
else:
    print("   FAIL: antenna won't switch on, check power (3.3V and GND)")

# Step 4: does the RST wire really reset the chip?
wreg(0x2A, 0x55)
rst.value(0)
sleep_ms(50)
rst.value(1)
sleep_ms(100)
after = rreg(0x2A)
print("4) After a RST pulse, register reads:", hex(after), "(should NOT be 0x55)")
if after == 0x55:
    print("   FAIL: RST wire is not connected to the right pin")
else:
    print("   OK: RST works")

print("=== done ===")