"""Lists sections and symbols of ARM ELF relocatable objects.
Usage: python3 -I elfsyms.py sections|defs|undefs|dups OBJ...
"""
import struct
import sys


def read_object(path):
    blob = open(path, 'rb').read()
    shoff, = struct.unpack_from('<I', blob, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', blob, 0x2e)
    headers = [struct.unpack_from('<IIIIIIIIII', blob, shoff + i * shentsize) for i in range(shnum)]
    names_at = headers[shstrndx][4]

    def cstr(offset):
        return blob[offset:blob.index(b'\0', offset)].decode('latin-1')

    sections = [dict(name=cstr(names_at + h[0]), type=h[1], flags=h[2], offset=h[4], size=h[5],
                     link=h[6], align=h[8], entsize=h[9]) for h in headers]
    symbols = []
    for s in sections:
        if s['type'] != 2:
            continue
        strtab = sections[s['link']]['offset']
        for i in range(s['size'] // 16):
            name, value, size, info, other, shndx = struct.unpack_from('<IIIBBH', blob, s['offset'] + i * 16)
            symbols.append(dict(name=cstr(strtab + name), value=value, size=size, bind=info >> 4,
                                kind=info & 15, shndx=shndx))
    return blob, sections, symbols


def main():
    mode, paths = sys.argv[1], sys.argv[2:]
    seen = {}
    for path in paths:
        blob, sections, symbols = read_object(path)
        if mode == 'sections':
            for s in sections:
                if s['flags'] & 2 and s['type'] in (1, 8):
                    print(f"{path}\t{s['name']}\t{s['size']}\t{s['align']}")
        for sym in symbols:
            if sym['bind'] != 1 or not sym['name']:
                continue
            defined = sym['shndx'] != 0
            if mode == 'defs' and defined:
                print(f"{path}\t{sym['name']}\t{sym['size']}\t{sections[sym['shndx']]['name'] if sym['shndx'] < 0xff00 else sym['shndx']}")
            if mode == 'undefs' and not defined:
                print(f"{path}\t{sym['name']}")
            if mode == 'dups' and defined:
                seen.setdefault(sym['name'], []).append(path)
    if mode == 'dups':
        for name, where in sorted(seen.items()):
            if len(where) > 1:
                print(name + '\t' + ' '.join(where))


if __name__ == "__main__":
    main()
