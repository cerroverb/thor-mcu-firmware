"""xrefs.py IMAGE: for every function of the MCU app image (see functions.py), the strings it loads (ADR or literal
pool words that point at printable text in the image), the peripheral and RAM addresses in its literal pool, and the
functions it calls. One block per function."""
import re
import struct
import sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS

BASE = 0x08002800
image = open(sys.argv[1], 'rb').read()
end = BASE + len(image)
starts = sorted(int(line.split()[0], 16) for line in open(sys.argv[2]))


def text_at(address):
    if not BASE <= address < end:
        return None
    m = re.match(rb'[\x20-\x7e\t\r\n]{3,}\x00', image[address - BASE:address - BASE + 120])
    return m[0][:-1].decode() if m else None


md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
md.skipdata = True
for start, stop in zip(starts, starts[1:] + [end]):
    strings, words, calls = [], [], []
    for ins in md.disasm(image[start - BASE:stop - BASE], start):
        if ins.mnemonic in ('ldr', 'adr') and '[pc' in ins.op_str or ins.mnemonic == 'adr':
            disp = int(re.search(r'#(-?0x[0-9a-f]+|-?\d+)', ins.op_str)[1], 0)
            target = ((ins.address + 4) & ~3) + disp
            if ins.mnemonic == 'adr':
                value = target
            elif BASE <= target <= end - 4:
                value, = struct.unpack_from('<I', image, target - BASE)
            else:
                continue
            s = text_at(value)
            if s is not None:
                strings.append(s)
            elif ins.mnemonic == 'ldr':
                words.append(value)
        elif ins.mnemonic == 'bl':
            calls.append(int(ins.op_str.lstrip('#'), 16))
    print(f'{start:08x} {stop - start}')
    for s in dict.fromkeys(strings):
        print(f'  str {s!r}')
    shown = [w for w in dict.fromkeys(words) if w >> 28 in (2, 4) or BASE <= w < end]
    if shown:
        print('  ref ' + ' '.join(f'{w:08x}' for w in shown))
    if calls:
        print('  calls ' + ' '.join(f'{c:08x}' for c in dict.fromkeys(calls)))
