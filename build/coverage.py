"""Matches every function of the image to a name and a defining object.
FUNCTIONS is the output of tools/functions.py, DEFS that of build/elfsyms.py defs over the built objects.
Usage: python3 -I coverage.py FUNCTIONS SYMBOLS DEFS LEDGER...
"""
import sys

functions_path, symbols_path, defs_path, ledgers = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
names = {}
for line in open(symbols_path):
    if not line.strip() or line.startswith('#'):
        continue
    addr, name = line.split()
    names.setdefault(int(addr, 16) & ~1, []).append(name)
claims = {}
for ledger in ledgers:
    for line in open(ledger):
        if line.strip() and not line.startswith('#'):
            cols = line.rstrip('\n').split('\t')
            claims.setdefault(int(cols[0], 16), []).append((cols[2], ledger.split('/')[-2], cols[3]))
defs = {}
for line in open(defs_path):
    obj, name = line.split('\t')[:2]
    defs.setdefault(name, []).append(obj.split('/')[-1])
for line in open(functions_path):
    addr, size = int(line.split()[0], 16), int(line.split()[1])
    candidates = names.get(addr, []) + [c[0] for c in claims.get(addr, [])] + ['func_%x' % (addr | 1)]
    found = sorted({(n, o) for n in candidates for o in defs.get(n, [])})
    tag = 'OK ' if found else 'MISSING'
    if len({o for _, o in found}) > 1:
        tag = 'DUP'
    print(f"{addr:08x} {size:5d} {tag} {' '.join(sorted(set(candidates)))} {found} {claims.get(addr, '')}")
