"""Compares the built binary with the answer key, in place and by region with addresses mapped through the symbols.

    python3 -I compare.py BUILT.bin KEY.bin BUILT.axf FUNCTIONS NAMES
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elfsyms import read_object  # noqa: E402

BASE = 0x08002800
VECTOR_BYTES = 51 * 4
RW_SIZE = 0x68
TABLE_SIZE = 0x20
RODATA_FIRST = 'atanhi'

built, key = open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read()
_, _, elf_symbols = read_object(sys.argv[3])
functions_path, names_path = sys.argv[4], sys.argv[5]

built_functions = {s['name']: s['value'] & ~1 for s in elf_symbols if s['kind'] == 2 and s['name']}
built_objects = {s['name']: s['value'] for s in elf_symbols if s['kind'] == 1 and s['name']}
built_sizes = {s['value'] & ~1: s['size'] for s in elf_symbols if s['kind'] == 2 and s['name']}
names = {}
for line in open(names_path):
    addr, name = line.split()
    names.setdefault(int(addr, 16) & ~1, []).append(name)



def region_table_at(blob):
    """File offset of the region table: its first word is the load address of the RW data at the end of the image."""
    rw_load = (BASE + len(blob) - RW_SIZE).to_bytes(4, 'little')
    at = blob.rfind(rw_load, len(blob) - RW_SIZE - 2 * TABLE_SIZE, len(blob) - RW_SIZE)
    if at < 0 or at % 4:
        raise SystemExit('region table not found')
    return at


key_table, built_table = region_table_at(key), region_table_at(built)
key_ro = int(next(a for a, ns in names.items() for n in ns if n == RODATA_FIRST)) - BASE
built_ro = built_objects[RODATA_FIRST] - BASE


def equal_count(a, b):
    return sum(x == y for x, y in zip(a, b))


# the built symbol size caps the extents of functions.txt, which run on into pools and trailing data
rows = []
for line in open(functions_path):
    addr, extent = int(line.split()[0], 16), int(line.split()[1])
    candidates = names.get(addr, []) + [f'func_{addr | 1:x}']
    name = next((n for n in candidates if n in built_functions), candidates[0])
    at = built_functions.get(name)
    end_in_key = min(addr + extent, BASE + key_ro) if addr < BASE + key_ro else addr + extent
    rows.append(dict(addr=addr, extent=end_in_key - addr, name=name, at=at))

# built address ranges and the key address each starts at, for mapping addresses back to the key
ranges = [(r['at'], r['at'] + max(built_sizes.get(r['at'], 0), r['extent']), r['addr']) for r in rows if r['at'] is not None]
ranges.append((BASE + built_ro, BASE + built_table, BASE + key_ro))
# the table names the image end (load address of the ZI region), so the end itself maps too
ranges.append((BASE + built_table, BASE + len(built) + 1, BASE + key_table))
ranges.sort()


def string_map():
    """Built address of each string byte mapped to the same string in the key, which may sit elsewhere."""
    mapping = {}
    i = built_ro
    while i < built_table:
        if i == built_ro or built[i - 1] == 0:
            end = built.find(b'\0', i, built_table)
            text = built[i:end + 1] if end >= 0 else b''
            found = key.find(text, key_ro, key_table) if len(text) > 1 else -1
            # a string may also be the tail of a longer one (armlink tail merging)
            while found > 0 and key[found - 1] != 0 and key.find(text, found + 1, key_table) > 0:
                found = key.find(text, found + 1, key_table)
            if found >= 0:
                for k in range(len(text)):
                    mapping[BASE + i + k] = BASE + found + k
        i += 1
    return mapping


strings = string_map()


def to_key(addr):
    if 0x20000000 <= addr < 0x20002000:
        return addr
    if addr in strings:
        return strings[addr]
    for lo, hi, key_lo in reversed(ranges):
        if lo <= (addr & ~1) < hi:
            return key_lo + addr - lo
    return None


def bl_target(blob, file_at):
    """Target of a Thumb BL at file offset file_at, or None."""
    if file_at < 0 or file_at + 4 > len(blob):
        return None
    hi, lo = int.from_bytes(blob[file_at:file_at + 2], 'little'), int.from_bytes(blob[file_at + 2:file_at + 4], 'little')
    if (hi & 0xf800) != 0xf000 or (lo & 0xd000) != 0xd000:
        return None
    s, j1, j2 = (hi >> 10) & 1, (lo >> 13) & 1, (lo >> 11) & 1
    offset = (s << 24) | ((1 - (j1 ^ s)) << 23) | ((1 - (j2 ^ s)) << 22) | ((hi & 0x3ff) << 12) | ((lo & 0x7ff) << 1)
    if s:
        offset -= 1 << 25
    return BASE + file_at + 4 + offset


def mapped_equal(built_off, key_off, length):
    """Equal bytes of a region when BL targets and address words are compared after mapping to key addresses."""
    good, i = 0, 0
    while i < length:
        b, k = built_off + i, key_off + i
        if b < len(built) and built[b] == key[k]:
            good, i = good + 1, i + 1
            continue
        matched = False
        for start in (i & ~1, (i & ~1) - 2):
            bt, kt = bl_target(built, built_off + start), bl_target(key, key_off + start)
            if start >= 0 and start + 4 <= length and bt is not None and kt is not None and to_key(bt) == kt:
                good, i, matched = good + (start + 4 - i), start + 4, True
                break
        if not matched:
            word = ((BASE + k) & ~3) - BASE - key_off
            if 0 <= word and word + 4 <= length:
                bw = int.from_bytes(built[built_off + word:built_off + word + 4], 'little')
                kw = int.from_bytes(key[key_off + word:key_off + word + 4], 'little')
                if to_key(bw) == kw:
                    good, i, matched = good + (word + 4 - i), word + 4, True
        if not matched:
            i += 1
    return good


print(f'size built {len(built)} key {len(key)} ({len(built) - len(key):+d})')
in_place = equal_count(built, key)
first = next((i for i, (a, b) in enumerate(zip(built, key)) if a != b), None)
print(f'in place: {in_place}/{len(key)} bytes equal, first difference',
      'none' if first is None else f'0x{BASE + first:08x}')

offset, moves = 0, []
for r in rows:
    if r['at'] is not None and r['at'] - r['addr'] != offset:
        offset = r['at'] - r['addr']
        moves.append(f"{r['name']} 0x{r['addr']:08x} {offset:+d}")
print('built minus key address, where it changes:', ', '.join(moves) if moves else 'never')
print('by region (bytes equal in place / equal with addresses mapped through the symbol table / region size)')
print(f'  vector table: {equal_count(built[:VECTOR_BYTES], key[:VECTOR_BYTES])} / '
      f'{mapped_equal(0, 0, VECTOR_BYTES)} / {VECTOR_BYTES}')
code_place = code_mapped = code_total = 0
equal_functions, report = 0, []
for r in rows:
    if r['addr'] >= BASE + key_ro:
        continue
    length = r['extent']
    code_total += length
    if r['at'] is None:
        report.append(f"    {r['name']} 0x{r['addr']:08x}: not in the build")
        continue
    built_length = built_sizes.get(r['at'], length)
    place = equal_count(built[r['addr'] - BASE:r['addr'] - BASE + length], key[r['addr'] - BASE:r['addr'] - BASE + length])
    good = mapped_equal(r['at'] - BASE, r['addr'] - BASE, length)
    code_place += place
    code_mapped += good
    if good == length and built_length <= length:
        equal_functions += 1
    else:
        report.append(f"    {r['name']} 0x{r['addr']:08x}: {length - good} of {length} bytes differ"
                      + (f', built size {built_length}' if built_length not in (0, length) else ''))
print(f'  code ({len([r for r in rows if r["addr"] < BASE + key_ro])} functions incl. startup and microlib): '
      f'{code_place} / {code_mapped} / {code_total}, {equal_functions} functions equal apart from addresses')
print('\n'.join(report))
ro_length = key_table - key_ro
key_strings = set(key[key_ro:key_table].split(b'\0'))
built_strings = set(built[built_ro:built_table].split(b'\0'))
print(f'  rodata 0x{BASE + key_ro:08x}, built 0x{BASE + built_ro:08x} ({built_table - built_ro} bytes built, {ro_length} key): '
      f'{equal_count(built[key_ro:key_table], key[key_ro:key_table])} / {mapped_equal(built_ro, key_ro, ro_length)} / {ro_length}')
print(f'    strings of the key missing in the build: {sorted(key_strings - built_strings)}; extra in the build: {sorted(built_strings - key_strings)}')
print(f'  region table: {equal_count(built[built_table:built_table + TABLE_SIZE], key[key_table:key_table + TABLE_SIZE])} / '
      f'{mapped_equal(built_table, key_table, TABLE_SIZE)} / {TABLE_SIZE}')
print('    built', ' '.join(built[built_table + i:built_table + i + 4][::-1].hex() for i in range(0, TABLE_SIZE, 4)))
print('    key  ', ' '.join(key[key_table + i:key_table + i + 4][::-1].hex() for i in range(0, TABLE_SIZE, 4)))
print(f'  RW init data: {equal_count(built[-RW_SIZE:], key[-RW_SIZE:])} / {mapped_equal(len(built) - RW_SIZE, len(key) - RW_SIZE, RW_SIZE)} / {RW_SIZE}')
total_mapped = (mapped_equal(0, 0, VECTOR_BYTES) + code_mapped + mapped_equal(built_ro, key_ro, ro_length)
                + mapped_equal(built_table, key_table, TABLE_SIZE) + mapped_equal(len(built) - RW_SIZE, len(key) - RW_SIZE, RW_SIZE))
print(f'total with addresses mapped: {total_mapped}/{len(key)} bytes equal')
