"""Looks for runs of 16 or more bytes that a set of files shares with the stock firmware or with Arm microlib code.
Ported from cerroverb/odin3-controller-mod, patcher/scan_overlap.py.

    python3 -I scan_overlap.py STOCK.bin [--lib ARCHIVE]... [--names FILE] FILE...

Each FILE is scanned as raw bytes, and every hex dump inside it (16 or more two-digit hex bytes separated by
spaces, or 32 or more hex digits in a row) is also decoded and scanned. A .o3d delta is scanned as a whole and its
literal data on its own. --lib takes an armar archive (for example mc_p.l of Arm Compiler 6), the executable
sections of its ELF members are the reference. --names takes a file of identifiers, one per line: a run that lies
inside one of them (a function or object name that the stock image also holds as a debug string) is listed as a
name and not counted. Prints every run found and exits 1 when a run is not a listed name.
"""
import argparse
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apply_patch import read_delta  # noqa: E402

RUN = 16
SHF_EXECINSTR = 0x4
SHT_PROGBITS = 1
HEX_SPACED = re.compile(rb'(?:\b[0-9a-fA-F]{2}(?: |$)){16,}')
HEX_PLAIN = re.compile(rb'\b[0-9a-fA-F]{32,}\b')


def archive_members(path):
    data = open(path, 'rb').read()
    if not data.startswith(b'!<arch>\n'):
        sys.exit(f'{path}: not an ar archive')
    at = 8
    while at + 60 <= len(data):
        name = data[at:at + 16].decode('latin-1').strip()
        size = int(data[at + 48:at + 58])
        yield name, data[at + 60:at + 60 + size]
        at += 60 + size + (size & 1)


def code_sections(obj):
    """Executable PROGBITS sections of a little-endian ELF32 object."""
    if obj[:4] != b'\x7fELF' or obj[4] != 1 or obj[5] != 1:
        return
    shoff, = struct.unpack_from('<I', obj, 0x20)
    shentsize, shnum = struct.unpack_from('<HH', obj, 0x2e)
    for i in range(shnum):
        _, sh_type, flags, _, offset, size = struct.unpack_from('<IIIIII', obj, shoff + i * shentsize)
        if sh_type == SHT_PROGBITS and flags & SHF_EXECINSTR and size:
            yield i, obj[offset:offset + size]


def build_index(stock_path, libs):
    windows = {}

    def add(blob, origin):
        for at in range(len(blob) - RUN + 1):
            windows.setdefault(blob[at:at + RUN], (origin, at))

    add(open(stock_path, 'rb').read(), 'stock')
    for lib in libs:
        for member, obj in archive_members(lib):
            for index, code in code_sections(obj):
                add(code, f'{os.path.basename(lib)}:{member} section {index}')
    return windows


def runs_in(blob, windows):
    """Maximal stretches of blob covered by shared 16-byte windows: (start, length, origin of the first window)."""
    found, at = [], 0
    while at <= len(blob) - RUN:
        origin = windows.get(blob[at:at + RUN])
        if origin is None:
            at += 1
            continue
        end = at + RUN
        while end < len(blob) and blob[end - RUN + 1:end + 1] in windows:
            end += 1
        found.append((at, end - at, origin))
        at = end
    return found


def decoded_hex(text):
    for m in HEX_SPACED.finditer(text):
        yield m.start(), bytes.fromhex(m.group().decode())
    for m in HEX_PLAIN.finditer(text):
        digits = m.group()[:len(m.group()) & ~1]
        yield m.start(), bytes.fromhex(digits.decode())


def scan_file(path, windows):
    blob = open(path, 'rb').read()
    hits = [('bytes', at, n, origin) for at, n, origin in runs_in(blob, windows)]
    for text_at, decoded in decoded_hex(blob):
        hits += [(f'hex dump at byte {text_at}', at, n, origin) for at, n, origin in runs_in(decoded, windows)]
    if path.endswith('.o3d'):
        delta = read_delta(blob)
        literal = b''.join(op[1] for op in delta['ops'] if op[0] == 'literal')
        hits += [('literal data', at, n, origin) for at, n, origin in runs_in(literal, windows)]
        print(f'{path}: {len(literal)} literal bytes in {sum(op[0] == "literal" for op in delta["ops"])} runs')
    return hits


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('stock')
    parser.add_argument('--lib', action='append', default=[])
    parser.add_argument('--names')
    parser.add_argument('files', nargs='+')
    args = parser.parse_args()
    windows = build_index(args.stock, args.lib)
    names = open(args.names, 'rb').read().split() if args.names else []
    total = named = 0
    for path in args.files:
        blob = open(path, 'rb').read()
        for where, at, n, origin in scan_file(path, windows):
            run = blob[at:at + n] if where == 'bytes' else None
            if run and any(run in name for name in names):
                named += 1
                print(f'NAME {path} offset {at}, {run.decode()}')
                continue
            total += 1
            print(f'MATCH {path} ({where}) offset {at}, {n} bytes, also in {origin[0]} at {origin[1]}')
    print(f'{len(args.files)} files scanned, {total} runs of {RUN} or more shared bytes, {named} runs inside listed names')
    sys.exit(1 if total else 0)


if __name__ == '__main__':
    main()
