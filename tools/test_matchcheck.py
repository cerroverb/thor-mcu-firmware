"""Self-test of tools/matchcheck.py on a synthetic image: MATCH for a small armcc 5.04 b82 function, DIFF for each
single change to the image.

    python3 -I tools/test_matchcheck.py
"""
import os, struct, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matchcheck as mc

SOURCE = b'''extern int func_8003935(int mask);
extern volatile unsigned D_20000010;
int poll_flag(int mask)
{
    while (!func_8003935(mask))
        ;
    D_20000010 |= 1u << 3;
    return mask + 7;
}
'''
ADDR, CALLEE, DATA = 0x08003000, 0x08003935, 0x20000010


def bl(at, target):
    off = target - (at + 4)
    return struct.pack('<HH', 0xf000 | (off >> 12) & 0x7ff, 0xf800 | (off >> 1) & 0x7ff)


def verdict(obj, key):
    return mc.Check(obj, bytes(key), {}).function('poll_flag', ADDR, size)


with tempfile.TemporaryDirectory() as source_folder, tempfile.TemporaryDirectory() as folder:
    src = os.path.join(source_folder, 'poll.c')
    open(src, 'wb').write(SOURCE)
    obj = mc.compiled(src, '5.04/b82', ['--cpu=Cortex-M0', '-O2'], [], folder)
shndx, start, end = obj.function('poll_flag')
size = end - start
key = bytearray(0x2000)
key[ADDR - mc.BASE:ADDR - mc.BASE + size] = obj.bytes_of(shndx)[start:end]
patched = {}
for offset, kind, index in obj.relocations(shndx):
    at = ADDR + offset - start
    word = bl(at, CALLEE & ~1) if kind == mc.R_ARM_THM_CALL else struct.pack('<I', DATA)
    key[at - mc.BASE:at - mc.BASE + 4] = word
    patched[kind] = at - mc.BASE
assert set(patched) == {mc.R_ARM_THM_CALL, mc.R_ARM_ABS32}, patched
failures = []
if verdict(obj, key) is not None:
    failures.append(f'linked image: {verdict(obj, key)}')
for what, change in (('first byte', lambda k: k.__setitem__(ADDR - mc.BASE, k[ADDR - mc.BASE] ^ 1)),
                     ('call target', lambda k: k.__setitem__(slice(patched[mc.R_ARM_THM_CALL], patched[mc.R_ARM_THM_CALL] + 4),
                                                             bl(mc.BASE + patched[mc.R_ARM_THM_CALL], CALLEE + 1))),
                     ('literal', lambda k: k.__setitem__(patched[mc.R_ARM_ABS32], 0x14))):
    changed = bytearray(key)
    change(changed)
    if verdict(obj, changed) is None:
        failures.append(f'{what} changed and still MATCH')
print('\n'.join(failures) or f'checker self-test passed ({size} byte function)')
sys.exit(1 if failures else 0)
