"""Writes an O3D1 delta (format in apply_patch.py) that turns the stock image into a modified one.
Ported from cerroverb/odin3-controller-mod, patcher/make_delta.py.

    python3 -I make_delta.py STOCK.bin MODIFIED.bin OUT.o3d

Greedy: at every position of the modified image the longest run that also occurs in the stock image is copied when
it is at least MIN_COPY bytes long, everything else becomes literal data. So the literal data holds no run of
MIN_COPY or more bytes that occurs in the stock image.
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apply_patch import MAGIC, OP_COPY, OP_LITERAL, apply_delta, read_delta  # noqa: E402

MIN_COPY = 8


def longest_match(stock, index, image, at):
    best_offset, best_length = 0, 0
    for offset in index.get(image[at:at + MIN_COPY], ()):
        length = MIN_COPY
        while at + length < len(image) and offset + length < len(stock) and image[at + length] == stock[offset + length]:
            length += 1
        if length > best_length:
            best_offset, best_length = offset, length
    return best_offset, best_length


def operations(stock, image):
    index = {}
    for offset in range(len(stock) - MIN_COPY + 1):
        index.setdefault(stock[offset:offset + MIN_COPY], []).append(offset)
    ops, literal, at = [], bytearray(), 0
    while at < len(image):
        offset, length = longest_match(stock, index, image, at)
        if length >= MIN_COPY:
            if literal:
                ops.append(('literal', bytes(literal)))
                literal = bytearray()
            ops.append(('copy', offset, length))
            at += length
        else:
            literal.append(image[at])
            at += 1
    if literal:
        ops.append(('literal', bytes(literal)))
    return ops


def encode(stock, image, ops):
    out = bytearray(MAGIC)
    out += struct.pack('<I', len(stock)) + hashlib.sha256(stock).digest()
    out += struct.pack('<I', len(image)) + hashlib.sha256(image).digest()
    out += struct.pack('<I', len(ops))
    for op in ops:
        if op[0] == 'copy':
            out += struct.pack('<BII', OP_COPY, op[1], op[2])
        else:
            out += struct.pack('<BI', OP_LITERAL, len(op[1])) + op[1]
    return bytes(out)


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    stock, image = open(sys.argv[1], 'rb').read(), open(sys.argv[2], 'rb').read()
    blob = encode(stock, image, operations(stock, image))
    if apply_delta(stock, read_delta(blob)) != image:
        sys.exit('delta does not reproduce the image')
    with open(sys.argv[3], 'wb') as f:
        f.write(blob)
    print(f'{sys.argv[3]}: {len(blob)} bytes')


if __name__ == '__main__':
    main()
