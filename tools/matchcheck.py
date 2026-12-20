"""Compiles one function with a pinned compiler (armcc or Arm Compiler 6) and compares its bytes with the AYN Thor
controller MCU firmware, or checks every function a ledger lists.

    python3 -I matchcheck.py <source> <symbol> <addr hex> <size> <build> [--symbols=<file>] [--include=<dir>...]
                             [compiler flags...]
    python3 -I matchcheck.py --ledger=<file> [--symbols=<file>] [--include=<dir>...] [--jobs=<n>]

build is a folder under /opt/odin3-mcu-matchcheck/toolchain (5.04/b82, ac6/6.18). --symbols names a file of
"<hex address> <symbol>" lines. A ledger has tab separated lines of address, size, symbol, source, build and flags.
MATCH means no banned construct in the preprocessed source, the exact size, every unrelocated byte equal and every
relocated word holding the address the object asks for. Anything else is a DIFF.
"""
import concurrent.futures
import hashlib
import itertools
import os
import re
import struct
import subprocess
import sys
import tempfile

# root-owned under /opt and no environment override, so the account that writes the sources cannot change them
OPT = '/opt/odin3-mcu-matchcheck'
WIBO = os.path.join(OPT, 'toolchain', 'wibo')
CODE = '/opt/thor-mcu-answer-key/mcuapp_firmware.bin'
CODE_SHA256_FILE = '/opt/thor-mcu-answer-key/mcuapp_firmware.bin.sha256'
BASE = 0x08002800

# what hands the compiler bytes instead of C, searched with string and character literals emptied
BANNED = re.compile(
    r'\b_*asm_*\b'
    r'|\b(section|alias|weakref|naked|incbin|__emit|__at|_Pragma)\b'
    r'|__declspec(?!\s*\(\s*(noinline|noreturn|nothrow)\s*\))'
    r'|^[ \t]*(#|%:)[ \t]*pragma', re.M)
LITERAL = re.compile(r'"(\\.|[^"\\\n])*"|\'(\\.|[^\'\\\n])*\'')
# armcc options that only change code generation, nothing that names a file
FLAG = re.compile(
    r'-O[0-3]|-Otime|-Ospace|-g'
    r'|--(cpu|fpu|fpmode|apcs|bss_threshold|min_array_alignment|pointer_alignment|library_interface'
    r'|locale|diag_suppress|diag_warning|diag_error|diag_remark)=[A-Za-z0-9_/.,+-]+'
    r'|--[a-z][a-z0-9_]*')
FILE_FLAG = ('--preinclude', '--via', '--feedback', '--profile', '--pch', '--create_pch', '--use_pch',
             '--sys_include', '--kandr_include', '--default_extension', '--output', '--errors', '--depend',
             '--list', '--asm', '--md', '--workdir', '--project', '--reinitialize_workdir', '--translate',
             '--arm_linux', '--configure', '--interleave')

# armclang options that only change code generation, nothing that names a file, a plugin or an LLVM option
CLANG_FLAG = re.compile(
    r'-O[0-3sz]|-mcpu=[a-z0-9.+-]+|-mthumb|-mfloat-abi=(soft|softfp|hard)|-mfpu=[a-z0-9-]+|-mno-unaligned-access'
    r'|-std=[a-z0-9+]+|-g|-gdwarf-[2-5]|-W[a-z0-9-]*'
    r'|-f(no-)?(?!plugin|profile|sanitize|save|debug-prefix|macro-prefix|file-prefix|embed|ld|use-ld)[a-z0-9-]+'
    r'(=[a-z0-9_]+)?')

SHT_PROGBITS, SHT_REL, SHT_RELA = 1, 9, 4
SHF_WRITE, SHF_EXECINSTR, SHF_MERGE, SHF_STRINGS = 1, 4, 0x10, 0x20
STT_OBJECT, STT_FUNC, STT_SECTION = 1, 2, 3
R_ARM_NONE, R_ARM_ABS32, R_ARM_THM_CALL, R_ARM_THM_PC8 = 0, 2, 10, 11


def cstring(table, offset):
    return table[offset:table.index(b'\0', offset)].decode('latin-1')


class Obj:
    """An ELF32 little-endian relocatable object: sections, symbols and REL entries."""

    def __init__(self, path):
        d = self.d = open(path, 'rb').read()
        if d[:6] != b'\x7fELF\x01\x01':
            raise SystemExit('the compiler wrote no ELF32 little-endian object')
        shoff, = struct.unpack_from('<I', d, 0x20)
        shentsize, shnum, shstrndx = struct.unpack_from('<HHH', d, 0x2e)
        if not shnum:
            raise SystemExit('object with extended section numbering, not handled')
        # name, type, flags, addr, offset, size, link, info, addralign, entsize
        self.secs = [struct.unpack_from('<10I', d, shoff + i * shentsize) for i in range(shnum)]
        self.sec_names = [cstring(self.bytes_of(shstrndx), s[0]) for s in self.secs]
        symtab = next(s for s in self.secs if s[1] == 2)
        names = self.bytes_of(symtab[6])
        self.syms = []  # (name, value, size, type, section index)
        for i in range(symtab[5] // 16):
            st_name, value, size, info, _, shndx = struct.unpack_from('<IIIBBH', d, symtab[4] + i * 16)
            self.syms.append((cstring(names, st_name), value, size, info & 0xf, shndx))

    def bytes_of(self, index):
        s = self.secs[index]
        return self.d[s[4]:s[4] + s[5]] if s[1] != 8 else b''  # (SHT_NOBITS holds nothing)

    def relocations(self, index):
        """[(offset, type, symbol index)] of the REL sections that apply to a section."""
        out = []
        for s in self.secs:
            if s[7] != index or s[1] not in (SHT_REL, SHT_RELA):
                continue
            if s[1] == SHT_RELA:
                raise SystemExit('RELA relocations, not handled')
            for j in range(s[5] // 8):
                offset, info = struct.unpack_from('<II', self.d, s[4] + j * 8)
                out.append((offset, info & 0xff, info >> 8))
        return out

    def function(self, symbol):
        """(section index, start, end) of a function: it ends where the next function of its section starts."""
        found = [s for s in self.syms if s[0] == symbol and s[4]]
        if not found:
            raise SystemExit(f'{symbol} is not defined in the object')
        _, value, _, kind, shndx = found[0]
        if len(found) > 1 or kind != STT_FUNC:
            raise SystemExit(f'{symbol} is not one function')
        sec = self.secs[shndx]
        if sec[1] != SHT_PROGBITS or not sec[2] & SHF_EXECINSTR:
            raise SystemExit(f'{symbol} is not in an executable section')
        start = value & ~1
        later = [v & ~1 for _, v, _, k, sh in self.syms if sh == shndx and k == STT_FUNC and v & ~1 > start]
        return shndx, start, min(later + [sec[5]])

    def pool_start(self, index, start, end):
        """Offset of the literal pool: the first $d after the last $t, or None (a $d between two $t is a jump table)."""
        marks = [(value - start, name[1]) for name, value, _, _, shndx in self.syms
                 if shndx == index and name[:2] in ('$d', '$t') and name[2:3] in ('', '.') and start <= value < end]
        last_code = max([o for o, kind in marks if kind == 't'], default=0)
        data = [o for o, kind in marks if kind == 'd' and o >= last_code]
        return min(data) if data else None


def thumb_call_target(pair, at):
    """The target of a Thumb BL at address at, or None. Only the +-4 MB form, which covers the whole flash."""
    high, low = struct.unpack('<HH', pair)
    if high >> 11 != 0x1e or low >> 11 != 0x1f:
        return None
    off = ((high & 0x7ff) << 12) | ((low & 0x7ff) << 1)
    off = off - (1 << 23) if off & 0x400000 else off
    return at + 4 + off


def symbol_file(path):
    """{symbol: address} of a file of "<hex address> <symbol>" lines."""
    names = {}
    for line in open(path, encoding='utf-8'):
        line = line.split('#')[0].split()
        if line:
            names[line[1]] = int(line[0], 16)
    return names


class Check:
    def __init__(self, obj, key, names):
        self.obj, self.key, self.names = obj, key, names
        self.current = None  # (section, start, firmware address) of the function being checked

    def address_of(self, name):
        """The firmware address a symbol name stands for, or None."""
        m = re.fullmatch(r'(?:func|D)_([0-9A-Fa-f]+)', name)
        return int(m[1], 16) if m else self.names.get(name)

    def named(self, index, addend):
        """(firmware address, None) the relocation's symbol plus addend names, or (None, why not)."""
        name, value, _, kind, shndx = self.obj.syms[index]
        if kind == STT_SECTION and self.current and shndx == self.current[0]:
            # a word that points into the function itself (a jump table): the same offset in the firmware function
            return self.current[2] + addend - self.current[1], None
        if kind == STT_SECTION:  # the compiler named a section, find what lies there
            at = [s for s in self.obj.syms if s[4] == shndx and s[3] in (STT_FUNC, STT_OBJECT) and s[1] & ~1 == addend]
            if len(at) != 1:
                return None, f'{self.obj.sec_names[shndx]}+{addend:#x} is no named symbol'
            name, addend = at[0][0], 0
        address = self.address_of(name)
        if address is None:
            return None, f'no firmware address known for {name}'
        return address + addend, None

    def same_data(self, index, addend, firmware):
        """Why a literal that points into our object's read-only data does not point at the same bytes in the firmware."""
        name, value, _, kind, shndx = self.obj.syms[index]
        sec = self.obj.secs[shndx]
        if sec[1] != SHT_PROGBITS or sec[2] & (SHF_WRITE | SHF_EXECINSTR):
            return f'{name} is not read-only data'
        data = self.obj.bytes_of(shndx)
        start = (0 if kind == STT_SECTION else value) + addend
        if not 0 <= start < len(data):
            return f'{name}+{addend:#x} is outside its section'
        if sec[2] & SHF_STRINGS or self.obj.sec_names[shndx] == '.conststring':
            end = data.index(b'\0', start) + 1
        elif sec[2] & SHF_MERGE and sec[9]:  # a mergeable constant section (.rodata.cst8): the whole constant
            end = (start // sec[9] + 1) * sec[9]
        else:
            holds = [s for s in self.obj.syms if s[4] == shndx and s[3] == STT_OBJECT and s[1] <= start < s[1] + s[2]]
            if len(holds) != 1:
                return f'{name}+{addend:#x} is data of unknown length'
            end = holds[0][1] + holds[0][2]
        if any(start - 3 <= r[0] < end for r in self.obj.relocations(shndx)):
            return f'{name}+{addend:#x} is data with relocations'
        offset = firmware - BASE
        if not 0 <= offset <= len(self.key) - (end - start) or self.key[offset:offset + end - start] != data[start:end]:
            return f'the firmware holds other bytes at {firmware:#x} than {name}+{addend:#x}'
        return None

    def relocation(self, kind, index, ours, firmware, at):
        """Why a relocated word of ours does not stand for the firmware's word at address at, or None."""
        name = self.obj.syms[index][0]
        if kind == R_ARM_THM_CALL:
            target, asked = thumb_call_target(firmware, at), thumb_call_target(ours, 0)
            if target is None or asked is None:
                return f'call to {name}: ours {ours.hex()} firmware {firmware.hex()}'
            want, why = self.named(index, asked)
            if why:
                return why
            if not want & 1 or want & ~1 != target:
                return f'call to {name} asks for {want:#x}, the firmware has {firmware.hex()} to {target:#x}'
            return None
        if kind == R_ARM_ABS32:
            addend, firmware_word = struct.unpack('<I', ours)[0], struct.unpack('<I', firmware)[0]
            want, why = self.named(index, addend)
            if not why:
                return None if firmware_word == want else f'literal {name} asks for {want:#x}, the firmware holds {firmware_word:#x}'
            if self.obj.syms[index][4]:
                return self.same_data(index, addend, firmware_word)
            return why
        return f'relocation type {kind} to {name} is not checked'

    def function(self, symbol, addr, size):
        """The differences between our function and the firmware's bytes, as lines, or None for a match."""
        shndx, start, end = self.obj.function(symbol)
        self.current = (shndx, start, addr)
        code = self.obj.bytes_of(shndx)[start:end]
        want = self.key[addr - BASE:addr - BASE + size]
        if len(want) != size:
            return [f'{addr:#x}+{size:#x} is outside the firmware image']
        pool = self.obj.pool_start(shndx, start, end)
        if len(code) != size and (pool is None or (len(code) - size) % 4 or not pool <= size < len(code)):
            return [f'our {symbol} is {len(code)} bytes, the firmware function {size}']
        relocations = {offset - start: (kind, index) for offset, kind, index in self.obj.relocations(shndx)
                       if kind != R_ARM_NONE and 0 <= offset - start < len(code)}
        lines, compared = [], set()
        lines += self.pc_loads(code, size, pool, relocations, start, addr, compared)
        for o, (kind, index) in sorted(relocations.items()):
            if o >= size or kind == R_ARM_THM_PC8 or (size != len(code) and o >= pool):  # (pc_loads did these)
                continue
            if o + 4 > size or compared & set(range(o, o + 4)):
                lines.append(f'  +{o:#x}: relocation over the end or over another one')
                continue
            compared.update(range(o, o + 4))
            why = self.relocation(kind, index, code[o:o + 4], want[o:o + 4], addr + o)
            if why:
                lines.append(f'  +{o:#x}: {why}')
        words = sorted({i & ~3 for i in range(size) if i not in compared and code[i] != want[i]})
        lines += [f'  +{o:#x}: ours {code[o:o + 4].hex()} firmware {want[o:o + 4].hex()}' for o in words[:8]]
        if len(words) > 8:
            lines.append(f'  and {len(words) - 8} more words')
        return lines or None

    def pc_loads(self, code, size, pool, relocations, start, addr, compared):
        """Why our literal loads do not stand for the firmware's, allowing for pool words armlink --merge_litpools dropped."""
        lines, loads = [], {}  # pool offset: [(instruction offset, firmware address it loads)]
        for o, (kind, index) in sorted(relocations.items()):
            if kind != R_ARM_THM_PC8:
                continue
            ours, = struct.unpack_from('<H', code, o)
            theirs, = struct.unpack_from('<H', self.key, addr - BASE + o)
            name, value, _, _, shndx = self.obj.syms[index]
            addend = (((ours & 0xff) << 2) + 4 & 0x3ff) - 4  # REL addend of THM_PC8, -4 as usual
            target = value + addend + 4 - start
            compared.update((o, o + 1))
            if (ours >> 11 != 0x09 or theirs >> 8 != ours >> 8 or pool is None or target < pool
                    or target > len(code) - 4 or (target - pool) % 4):
                lines.append(f'  +{o:#x}: literal load of {name}: ours {ours:04x} firmware {theirs:04x}')
                continue
            loads.setdefault(target, []).append((o, ((addr + o + 4) & ~3) + (theirs & 0xff) * 4))
        if pool is None:
            return lines
        inside = lambda at: addr + pool <= at < addr + size
        # armlink may have dropped or left unused the words the firmware never loads from its own pool
        elsewhere = sorted(t for t, uses in loads.items() if not any(inside(at) for _, at in uses))
        count = (len(code) - size) // 4
        if count > len(elsewhere):
            return lines + [f'  the firmware is {len(code) - size} bytes shorter than ours, but only'
                            f' {len(elsewhere)} pool words are loaded from elsewhere']
        attempts = []
        for dropped in itertools.combinations(elsewhere, count):
            attempt = self.pool_layout(code, size, pool, relocations, addr, loads, list(dropped))
            if not attempt[0]:
                compared.update(attempt[1])
                return lines
            attempts.append(attempt)
            if len(attempts) > 2000:
                break
        compared.update(attempts[0][1])
        return lines + attempts[0][0]

    def pool_layout(self, code, size, pool, relocations, addr, loads, dropped):
        """(why not, firmware offsets compared) for one choice of dropped pool words (see pc_loads)."""
        lines, compared = [], set()
        moved = lambda t: t - 4 * sum(1 for d in dropped if d < t)
        for target, uses in sorted(loads.items()):
            word = code[target:target + 4]
            for o, at in uses:
                if target not in dropped and at == addr + moved(target):
                    continue
                if addr + pool <= at < addr + size:
                    lines.append(f'  +{o:#x}: the firmware loads from {at:#x}, ours from {addr + moved(target):#x}')
                    continue
                # loaded from an equal word in another pool (armlink's --merge_litpools)
                if not BASE <= at <= BASE + len(self.key) - 4:
                    lines.append(f'  +{o:#x}: the firmware loads from {at:#x}, outside the image')
                    continue
                theirs_word = self.key[at - BASE:at - BASE + 4]
                if target in relocations:
                    why = self.relocation(*relocations[target], word, theirs_word, at)
                else:
                    why = None if word == theirs_word else f'loads {theirs_word.hex()} at {at:#x}, ours {word.hex()}'
                if why:
                    lines.append(f'  +{o:#x}: {why}')
        if not dropped and size == len(code):
            return lines, compared  # the pool is where ours is: the caller compares it with the rest
        o = 0
        while o < pool:  # ADRs into the pool must follow it
            half, = struct.unpack_from('<H', code, o)
            if half >> 11 in (0x1d, 0x1e, 0x1f):
                o += 4
                continue
            if half >> 11 == 0x14:
                target = ((o + 4) & ~3) + (half & 0xff) * 4
                theirs, = struct.unpack_from('<H', self.key, addr - BASE + o)
                if target >= pool:
                    compared.update((o, o + 1))
                    at = ((addr + o + 4) & ~3) + (theirs & 0xff) * 4
                    if theirs >> 8 != half >> 8 or at != addr + moved(target):
                        lines.append(f'  +{o:#x}: ADR into the pool: ours {half:04x} firmware {theirs:04x}')
            o += 2
        kept = [t for t in range(pool, len(code)) if not any(d <= t < d + 4 for d in dropped)]
        for t in kept:
            compared.add(moved(t))
        for t in sorted(relocations):
            if t >= pool and t not in dropped and relocations[t][0] != R_ARM_THM_PC8:
                at = moved(t)
                why = self.relocation(*relocations[t], code[t:t + 4], self.key[addr - BASE + at:addr - BASE + at + 4],
                                      addr + at)
                if why:
                    lines.append(f'  +{at:#x} (our +{t:#x}): {why}')
        relocated = {t + i for t in relocations if t >= pool for i in range(4)}
        differ = [moved(t) for t in kept if t not in relocated and code[t] != self.key[addr - BASE + moved(t)]]
        if differ:
            lines.append(f'  the pool differs at +{differ[0]:#x} and {len(differ) - 1} more bytes')
        return lines, compared


def armcc(build, arguments):
    """Runs armcc with nothing of the caller's environment (armcc reads options from ARMCC41_CCOPT and others)."""
    binary = os.path.join(OPT, 'toolchain', build, 'bin', 'armcc.exe')
    if not os.path.isfile(binary):
        raise SystemExit(f'no armcc {build} under {OPT}/toolchain')
    # FEX computes x87 in 64 bits by default (X87ReducedPrecision), the compiler folds constants with x87
    env = {'PATH': '/usr/bin:/bin', 'HOME': os.environ.get('HOME', '/'), 'FEX_X87REDUCEDPRECISION': '0'}
    run_compiler('armcc', [WIBO, binary] + arguments, env)


def armclang(build, arguments):
    """Runs Arm Compiler 6 natively with only HOME passed, where armclang finds its user-based license."""
    binary = os.path.join(OPT, 'toolchain', build, 'bin', 'armclang')
    if not os.path.isfile(binary):
        raise SystemExit(f'no armclang {build} under {OPT}/toolchain')
    env = {'PATH': '/usr/bin:/bin', 'HOME': os.environ.get('HOME', '/')}
    run_compiler('armclang', [binary, '--target=arm-arm-none-eabi'] + arguments, env)


def armclang_windows(build, arguments):
    """Runs an older Arm Compiler 6 from a Keil MDK installer (32-bit Windows binaries) under wibo, like armcc."""
    binary = os.path.join(OPT, 'toolchain', build, 'bin', 'armclang.exe')
    if not os.path.isfile(binary):
        raise SystemExit(f'no armclang {build} under {OPT}/toolchain')
    env = {'PATH': '/usr/bin:/bin', 'HOME': os.environ.get('HOME', '/'), 'FEX_X87REDUCEDPRECISION': '0'}
    run_compiler('armclang', [WIBO, binary, '--target=arm-arm-none-eabi'] + arguments, env)


def run_compiler(name, command, env):
    r = subprocess.run(command, capture_output=True, text=True, errors='replace', env=env, timeout=600)
    if r.returncode:
        raise SystemExit(f'{name} failed:\n{r.stdout}{r.stderr}')


def compiled(src, build, flags, includes, folder):
    """The object of a source, compiled from its preprocessed text after the banned check."""
    if re.fullmatch(r'\d\.\d+/b\d+', build):
        compiler, allowed, file_flags = armcc, FLAG, FILE_FLAG
    elif re.fullmatch(r'ac6/6\.\d+', build):
        compiler, allowed, file_flags = armclang, CLANG_FLAG, ()
    elif re.fullmatch(r'ac6w/6\.\d+', build):
        compiler, allowed, file_flags = armclang_windows, CLANG_FLAG, ()
    else:
        raise SystemExit(f'not a build name: {build}')
    if os.path.splitext(src)[1] not in ('.c',):
        raise SystemExit('the source must be a .c file')
    for flag in flags:
        if not allowed.fullmatch(flag) or flag.startswith(file_flags):
            raise SystemExit(f'{flag}: only code generation options pass')
    # the preprocessed text keeps the source's file name: armcc names a file's static initializer after it
    preprocessed, obj = os.path.join(folder, os.path.basename(src)), os.path.join(folder, 'object.o')
    compiler(build, ['-E'] + includes + flags + ['-o', preprocessed, src])
    banned = BANNED.search(LITERAL.sub('""', open(preprocessed, encoding='latin-1').read()))
    if banned:
        raise SystemExit(f'the source holds "{banned[0].strip()}": a match must come from plain C')
    compiler(build, ['-c'] + flags + ['-o', obj, preprocessed])
    return Obj(obj)


def verdicts(src, build, flags, includes, functions, key, names):
    """One line per (symbol, address, size) of a source, starting with MATCH or DIFF, and the number that match."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            check = Check(compiled(src, build, flags, includes, folder), key, names)
            results = []
            for symbol, addr, size in functions:
                try:
                    results.append(check.function(symbol, addr, size))
                except SystemExit as refusal:
                    results.append([f'  {refusal}'])
    except (SystemExit, OSError, subprocess.TimeoutExpired) as failure:
        results = [[f'  {failure}']] * len(functions)
    source_hash = hashlib.sha256(open(src, 'rb').read()).hexdigest()[:16] if os.path.isfile(src) else 'missing'
    out = []
    for (symbol, addr, size), lines in zip(functions, results):
        if lines is None:
            out.append(f'MATCH {symbol} {addr:#x} {size} bytes, {build} {" ".join(flags)}, '
                       f'source {os.path.relpath(src)} {source_hash}')
        else:
            out.append('\n'.join([f'DIFF {symbol} {addr:#x} in {os.path.relpath(src)}'] + lines))
    return out, sum(lines is None for lines in results)


def ledger(path):
    """{(source, build, flags): [(symbol, address, size)]} of a ledger."""
    groups = {}
    for number, line in enumerate(open(path, encoding='utf-8'), 1):
        if not line.strip() or line.startswith('#'):
            continue
        fields = line.rstrip('\n').split('\t')
        if len(fields) != 6:
            raise SystemExit(f'{path}:{number}: 6 tab separated fields expected')
        addr, size, symbol, src, build, flags = fields
        src = os.path.join(os.path.dirname(os.path.abspath(path)), src)
        groups.setdefault((src, build, tuple(flags.split())), []).append((symbol, int(addr, 16), int(size, 0)))
    return groups


def main():
    arguments = sys.argv[1:]
    option = lambda name: [a.split('=', 1)[1] for a in arguments if a.startswith(f'--{name}=')]
    symbols, ledgers, jobs = option('symbols'), option('ledger'), option('jobs')
    includes = ['-I' + folder for folder in option('include')]
    arguments = [a for a in arguments if not a.startswith(('--symbols=', '--include=', '--ledger=', '--jobs='))]
    if len(symbols) > 1 or len(ledgers) > 1 or (ledgers and arguments) or (not ledgers and len(arguments) < 5):
        raise SystemExit(__doc__)
    key = open(CODE, 'rb').read()
    if hashlib.sha256(key).hexdigest() != open(CODE_SHA256_FILE).read().split()[0]:
        raise SystemExit(f'the answer key {CODE} is not the recorded file: refusing to compare')
    names = symbol_file(symbols[0]) if symbols else {}
    if ledgers:
        groups = ledger(ledgers[0])
    else:
        src, symbol, addr, size, build = arguments[:5]
        groups = {(src, build, tuple(arguments[5:])): [(symbol, int(addr, 16), int(size, 0))]}
    work = lambda group: verdicts(group[0][0], group[0][1], list(group[0][2]), includes, group[1], key, names)
    with concurrent.futures.ThreadPoolExecutor(int(jobs[0]) if jobs else 1) as pool:
        matched = 0
        for lines, count in pool.map(work, groups.items()):
            print('\n'.join(lines), flush=True)
            matched += count
    total = sum(len(functions) for functions in groups.values())
    if ledgers:
        print(f'{matched} of {total} functions of {ledgers[0]} match')
    sys.exit(0 if matched == total else 1)


if __name__ == '__main__':
    main()
