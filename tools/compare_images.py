"""compare_images.py THOR ODIN [ODIN_LEDGER...]: matches each Thor function with an Odin 3 function whose
instructions are equal once call targets, branch offsets and literal pool loads are masked. THOR and ODIN are the
stock mcuapp_firmware.bin of each device. Ledgers, when given, name the Odin 3 functions, else their addresses are printed."""
import re, struct, sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
BASE = 0x08002800
md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)

def starts(image):
    end = BASE + len(image); calls = set()
    for at in range(0, len(image) - 3, 2):
        hi, lo = struct.unpack_from('<HH', image, at)
        if hi >> 11 == 0x1e and lo >> 11 == 0x1f:
            off = ((hi & 0x7ff) << 12) | ((lo & 0x7ff) << 1)
            off = off - (1 << 23) if off & 0x400000 else off
            t = BASE + at + 4 + off
            if BASE <= t < end: calls.add(t)
    for i in range(1, 48):
        v, = struct.unpack_from('<I', image, i * 4)
        if v & 1 and BASE <= v < end: calls.add(v & ~1)
    s = sorted(calls); return list(zip(s, s[1:] + [end]))

def shape(image, a, b):
    toks = []
    for ins in md.disasm(image[a - BASE:b - BASE], a):
        op = ins.op_str
        if ins.mnemonic.startswith('b') and ins.mnemonic not in ('bic', 'bics', 'bkpt'):
            op = '#'
        op = re.sub(r'\[pc, #-?0x[0-9a-f]+\]', '[pc]', op)
        op = re.sub(r'pc, #-?0x[0-9a-f]+', 'pc', op)
        toks.append(ins.mnemonic + ' ' + op)
        if ins.mnemonic in ('pop', 'bx') and ('pc' in op or 'lr' in op): break
    return tuple(toks)

thor, odin = (open(p, 'rb').read() for p in sys.argv[1:3])
names = {}
for led in sys.argv[3:]:
    for line in open(led):
        f = line.split('\t'); names[int(f[0], 16)] = f[2]
odin_shapes = {}
for a, b in starts(odin):
    odin_shapes.setdefault(shape(odin, a, b), []).append(a)
same = 0; total = 0
for a, b in starts(thor):
    total += 1; s = shape(thor, a, b); hit = odin_shapes.get(s)
    if hit: same += 1
    print(f'{a:08x} {b-a:5d} ' + (','.join(names.get(h, f'{h:08x}') for h in hit) if hit else '-'))
print(f'{same}/{total} Thor functions have an Odin 3 function of the same masked shape', file=sys.stderr)
