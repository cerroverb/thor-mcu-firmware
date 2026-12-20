"""functions.py IMAGE: lists the Thumb functions of the MCU app image (linked at 0x08002800), found as the targets of
BL instructions and of the vector table, with how often each is called and its extent up to the next start."""
import struct
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS

BASE = 0x08002800
image = open(sys.argv[1], 'rb').read()
end = BASE + len(image)
calls = {}
for at in range(0, len(image) - 3, 2):
    high, low = struct.unpack_from('<HH', image, at)
    if high >> 11 == 0x1e and low >> 11 == 0x1f:
        off = ((high & 0x7ff) << 12) | ((low & 0x7ff) << 1)
        off = off - (1 << 23) if off & 0x400000 else off
        target = BASE + at + 4 + off
        if BASE <= target < end:
            calls[target] = calls.get(target, 0) + 1
for i in range(1, 48):
    vector, = struct.unpack_from('<I', image, i * 4)
    if vector & 1 and BASE <= vector < end:
        calls.setdefault(vector & ~1, 0)
starts = sorted(calls)
for start, following in zip(starts, starts[1:] + [end]):
    print(f'{start:08x} {following - start:5d} calls {calls[start]}')
