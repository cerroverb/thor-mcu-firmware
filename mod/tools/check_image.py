"""Checks that an image fits the application area, keeps the stock initial SP and vector layout, and links no RAM
above the initial SP. Adapted from cerroverb/odin3-controller-mod mod/tools/check_image.py.

    python3 -I check_image.py IMAGE.bin STOCK.bin IMAGE.map

Exits 1 on the first failed check.
"""
import re
import struct
import sys

APP_BASE = 0x08002800
APP_AREA = 22 * 1024     # the stock GET_APP_SIZE reply
SRAM_BASE = 0x20000000
SRAM_MIN = 6 * 1024   # the Thor part has 6 KB (ThorOS DESIGN.md section 1)
VECTOR_WORDS = 51     # 16 system + 35 interrupt entries, up to __Vectors_End of the GD32E23x startup


def fail(msg):
    print("FAIL", msg)
    sys.exit(1)


def words(blob, count):
    return struct.unpack_from("<%dI" % count, blob, 0)


def linked_ram_end(map_text):
    m = re.search(r"Execution Region RW_IRAM1 \((?:Exec )?[Bb]ase: (0x[0-9a-fA-F]+),.*?Size: (0x[0-9a-fA-F]+)", map_text)
    if not m:
        fail("no RW_IRAM1 region in the map")
    return int(m.group(1), 16) + int(m.group(2), 16)


def main():
    image = open(sys.argv[1], "rb").read()
    stock = open(sys.argv[2], "rb").read()
    map_text = open(sys.argv[3]).read()
    end = APP_BASE + len(image)
    vec = words(image, VECTOR_WORDS)
    stock_vec = words(stock, VECTOR_WORDS)

    if len(image) > APP_AREA:
        fail("size %d > application area %d" % (len(image), APP_AREA))
    sp = vec[0]
    if sp != stock_vec[0]:
        fail("initial SP 0x%08x, stock 0x%08x" % (sp, stock_vec[0]))
    if not SRAM_BASE < sp <= SRAM_BASE + SRAM_MIN:
        fail("initial SP 0x%08x outside SRAM" % sp)
    if not (vec[1] & 1 and APP_BASE <= vec[1] - 1 < end):
        fail("reset vector 0x%08x not odd or outside the image" % vec[1])
    for i in range(2, VECTOR_WORDS):
        if (vec[i] == 0) != (stock_vec[i] == 0):
            fail("vector %d is 0x%08x, stock 0x%08x" % (i, vec[i], stock_vec[i]))
        if vec[i] and not (vec[i] & 1 and APP_BASE <= vec[i] - 1 < end):
            fail("vector %d 0x%08x not odd or outside the image" % (i, vec[i]))
    ram_end = linked_ram_end(map_text)
    if ram_end > sp:
        fail("linked RAM ends at 0x%08x, above the initial SP" % ram_end)
    print("ok: %d bytes (stock %d, %+d), ends 0x%08x of 0x%08x, SP 0x%08x, reset 0x%08x, RAM end 0x%08x"
          % (len(image), len(stock), len(image) - len(stock), end, APP_BASE + APP_AREA, sp, vec[1], ram_end))


main()
