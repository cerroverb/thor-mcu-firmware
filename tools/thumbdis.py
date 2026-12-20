"""thumbdis.py IMAGE START [COUNT]: Thumb disassembly of the MCU app image (linked at 0x08002800) from address START."""
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS

BASE = int(__import__("os").environ.get("BASE", "0x08002800"), 16)
image = open(sys.argv[1], "rb").read()
start = int(sys.argv[2], 16) & ~1
count = int(sys.argv[3]) if len(sys.argv) > 3 else 40
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
for n, ins in enumerate(md.disasm(image[start - BASE:], start)):
    if n == count:
        break
    print(f"{ins.address:08x}  {ins.bytes.hex():<9} {ins.mnemonic:<7} {ins.op_str}")
