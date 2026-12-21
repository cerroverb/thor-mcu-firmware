"""Stick math verification (change 7, MOD_STICK_FAST), from mod/: python3 -I test/stick_verify.py [random samples]

1. new_x/new_y of the stock get_left_stick (work/baseline, the image byte-identical to the stock firmware) in Unicorn
   for edge cases, a grid, sweeps of every angle and every field_y, and random samples; the same inputs through
   get_left_stick of the stick image (cache cleared, so the math runs) and through the plain ThorOS-style candidate
   (test/stick_host.c). Outputs are read before the debounce hold (hold_left_y_updates kept at 0).
2. The bound of src/stick/stick_math.c: stock sin/cos (test/stick_probe.c) against stick_angle_q30 for all 65536 angles,
   stick_radius_q30 against the exact curve for all 2^32 field pairs (host), the stock radius against the exact curve
   on samples, then BOUND_RADIUS_Q30 and BOUND_ANGLE_Q30 checked against what those give.
Exit status 1 when a check fails.
"""
import ctypes
import math
import multiprocessing
import os
import re
import struct
import subprocess
import sys

import numpy as np
from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, \
    UC_CPU_ARM_CORTEX_M0

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_tests import MEMORY_MAP, MOD, RETURN_MAGIC, SRAM_BASE, Mcu, check, failures, test_image  # noqa: E402

UPSTREAM = os.path.join(MOD, "..", "upstream", "thor-gamepad-mcu", "src")
STICK_IMAGE = "recovery-txdma-link-stick"
SCRATCH = SRAM_BASE + 0x1F00            # outside the 6 KB of the part, mapped in the emulator only
STACK = SRAM_BASE + 0x1E00
FIELD_CENTER = 32768
RANGE = 2400
Q30 = float(1 << 30)
# stock radius error, mod/README.md: two float roundings of the atan argument through sin(atan()) (slope at most
# 0.3849), the float tilt and the float r (half an ulp below 1 each), microlib atan and sin (assumed below 1e-12)
STOCK_RADIUS_BOUND = 0.3849 * (2.0 ** -23) * (1 + 2.0 ** -20) + 2 * 2.0 ** -25 + 1e-12


def sample_bytes(a, fy, fz):
    return bytes([0, 0x12, 0x34]) + struct.pack(">HHH", a, fy, fz)


class Firmware:
    """get_left_stick of one image after its reset path, in a Unicorn without instruction hooks."""

    def __init__(self, name):
        image, mapf = MOD + "/work/%s/thor.bin" % name, MOD + "/work/%s/thor.map" % name
        mcu = Mcu(image, mapf)
        mcu.power_on()
        mcu.run_reset()
        self.sym = mcu.sym
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M0)
        for base, size in MEMORY_MAP:
            self.uc.mem_map(base, size)
            self.uc.mem_write(base, bytes(mcu.uc.mem_read(base, size)))
        self.fallbacks = 0
        self.insns = 0
        if "stick_position_stock" in self.sym:
            entry = self.sym["stick_position_stock"] & ~1
            self.uc.hook_add(UC_HOOK_CODE, self._fallback, begin=entry, end=entry)

    def _fallback(self, uc, address, size, user):
        self.fallbacks += 1

    def _count(self, uc, address, size, user):
        self.insns += 1

    def call(self, name, *args):
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2), args):
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_MAGIC | 1)
        self.uc.emu_start(self.sym[name] | 1, RETURN_MAGIC, count=1000000)
        return self.uc.reg_read(UC_ARM_REG_R0)

    def left_stick(self, a, fy, fz):
        self.uc.mem_write(self.sym["axis_data_left"], sample_bytes(a, fy, fz))
        self.uc.mem_write(self.sym["hold_left_y_updates"], b"\x00\x00")
        if "stick_cache_left" in self.sym:
            self.uc.mem_write(self.sym["stick_cache_left"], b"\x00" * 12)
        self.call("get_left_stick", SCRATCH, SCRATCH + 2)
        return struct.unpack("<hh", self.uc.mem_read(SCRATCH, 4))

    def counted(self, fn, *args):
        hook = self.uc.hook_add(UC_HOOK_CODE, self._count)
        self.insns = 0
        fn(*args)
        self.uc.hook_del(hook)
        return self.insns


worker = {}


def run_chunk(job):
    name, inputs = job
    if name not in worker:
        worker[name] = Firmware(name)
    fw = worker[name]
    fw.fallbacks = 0
    out = np.array([fw.left_stick(int(a), int(fy), int(fz)) for a, fy, fz in inputs], dtype=np.int16)
    return out, fw.fallbacks


def run_all(pool, name, inputs):
    chunks = np.array_split(inputs, 256)
    parts = pool.map(run_chunk, [(name, c) for c in chunks])
    return np.concatenate([p[0] for p in parts]), sum(p[1] for p in parts)


def input_sets(n_random):
    rng = np.random.default_rng(20261220)
    full = np.arange(65536, dtype=np.uint32)
    edge_a = [0, 1, 2, 0x2000, 0x5555, 16383, 16384, 16385, 32767, 32768, 32769, 49151, 49152, 49153, 65533, 65534,
              65535]
    edge_fy = [0, 1, 2, 3, 100, 32767, 32768, 65534, 65535]
    edge_fz = [0, 1, 2, 32668, 32766, 32767, 32768, 32769, 32770, 32868, 65533, 65534, 65535]
    grid = np.round(np.arange(64) * 65535 / 63).astype(np.uint32)
    sets = {
        "edge cases": np.array([(a, y, z) for a in edge_a for y in edge_fy for z in edge_fz], dtype=np.uint32),
        "grid 64^3": np.array(np.meshgrid(grid, grid, grid, indexing="ij")).reshape(3, -1).T,
        "every angle at 4 tilts": np.concatenate([np.stack([full, np.full(65536, y), np.full(65536, z)], 1)
                                                  for y, z in ((65535, 32769), (1000, 40000), (5000, 33000),
                                                               (300, 32868))]).astype(np.uint32),
        "every field_y at 7 field_z": np.concatenate([np.stack([np.full(65536, 0x1234), full, np.full(65536, z)], 1)
                                                      for z in (32769, 32767, 32775, 33068, 27768, 65535, 0)
                                                      ]).astype(np.uint32),
        "random": rng.integers(0, 65536, size=(n_random, 3), dtype=np.uint32),
        "random near rest (field_y < 4096, field_z 32768 +- 512)":
            np.stack([rng.integers(0, 65536, n_random // 5), rng.integers(0, 4096, n_random // 5),
                      rng.integers(32768 - 512, 32769 + 512, n_random // 5)], 1).astype(np.uint32),
    }
    return sets


def host_library():
    work = os.path.join(MOD, "work", "stick-host")
    os.makedirs(work, exist_ok=True)
    lib = os.path.join(work, "stick_host.so")
    subprocess.run(["gcc", "-O2", "-fopenmp", "-shared", "-fPIC", "-Wall", "-DMOD_RECOVERY=1", "-DMOD_STICK_FAST=1",
                    "-I" + MOD + "/src/stick", "-I" + UPSTREAM, MOD + "/test/stick_host.c",
                    MOD + "/src/stick/stick_math.c", UPSTREAM + "/stickmath.c", "-lm", "-o", lib], check=True)
    host = ctypes.CDLL(lib)
    host.ref_radius.restype = ctypes.c_longdouble
    host.ref_radius.argtypes = (ctypes.c_uint32, ctypes.c_int32)
    host.ref_angle.argtypes = (ctypes.c_uint32, ctypes.POINTER(ctypes.c_longdouble), ctypes.POINTER(ctypes.c_longdouble))
    host.radius_scan.restype = ctypes.c_double
    host.radius_scan.argtypes = (ctypes.c_uint32, ctypes.c_uint32)
    host.candidate_position.argtypes = (ctypes.c_uint32,) * 3 + (ctypes.POINTER(ctypes.c_int16),) * 2
    return host


def candidate_outputs(host, inputs):
    x, y = ctypes.c_int16(), ctypes.c_int16()
    out = np.empty((len(inputs), 2), dtype=np.int16)
    for i, (a, fy, fz) in enumerate(inputs):
        host.candidate_position(int(a), int(fy), int(fz), ctypes.byref(x), ctypes.byref(y))
        out[i] = (x.value, y.value)
    return out


def source_bound(name):
    text = open(MOD + "/src/stick/stick_math.c").read()
    return int(re.search(r"#define %s (\d+)" % name, text).group(1))


def angle_errors(fw, host):
    """Exhaustive over angle_raw: max |stock - fast| and max |stock - exact| of sin and cos."""
    probe, sym = test_image("stick-probe", ("test/stick_probe.c",), [], "probe_stock_angle",
                            ("probe_stock_radius",))
    ls, lc = ctypes.c_longdouble(), ctypes.c_longdouble()
    fast_max = stock_max = 0.0
    for a in range(65536):
        for reg, value in ((UC_ARM_REG_R0, a), (UC_ARM_REG_R1, SCRATCH), (UC_ARM_REG_R2, SCRATCH + 8),
                           (UC_ARM_REG_SP, STACK), (UC_ARM_REG_LR, RETURN_MAGIC | 1)):
            probe.reg_write(reg, value)
        probe.emu_start(sym["probe_stock_angle"] | 1, RETURN_MAGIC, count=1000000)
        s, c = struct.unpack("<dd", probe.mem_read(SCRATCH, 16))
        fw.call("stick_angle_q30", a, SCRATCH, SCRATCH + 4)
        fs, fc = struct.unpack("<ii", fw.uc.mem_read(SCRATCH, 8))
        host.ref_angle(a, ctypes.byref(ls), ctypes.byref(lc))
        fast_max = max(fast_max, abs(s - fs / Q30), abs(c - fc / Q30))
        stock_max = max(stock_max, abs(s - float(ls.value)), abs(c - float(lc.value)))
    return fast_max, stock_max, (probe, sym)


def stock_radius_error(probe, host, inputs):
    uc, sym = probe
    worst = 0.0
    for fy, fz in inputs:
        if fz == FIELD_CENTER:
            continue
        for reg, value in ((UC_ARM_REG_R0, int(fy)), (UC_ARM_REG_R1, int(fz)), (UC_ARM_REG_SP, STACK),
                           (UC_ARM_REG_LR, RETURN_MAGIC | 1)):
            uc.reg_write(reg, value)
        uc.emu_start(sym["probe_stock_radius"] | 1, RETURN_MAGIC, count=1000000)
        r = struct.unpack("<f", struct.pack("<I", uc.reg_read(UC_ARM_REG_R0)))[0]
        worst = max(worst, abs(r - float(host.ref_radius(int(fy), int(fz) - FIELD_CENTER))))
    return worst


def main():
    n_random = int(sys.argv[1]) if len(sys.argv) > 1 else 1000000
    host = host_library()
    sets = input_sets(n_random)
    total = sum(len(v) for v in sets.values())
    print("stick math, %d inputs" % total)
    with multiprocessing.Pool(os.cpu_count()) as pool:
        for label, inputs in sets.items():
            stock, _ = run_all(pool, "baseline", inputs)
            fast, fallbacks = run_all(pool, STICK_IMAGE, inputs)
            cand = candidate_outputs(host, inputs)
            cand_diff = np.abs(cand.astype(np.int32) - stock)
            cand_bad = np.any(cand_diff != 0, axis=1)
            fast_bad = np.any(fast != stock, axis=1)
            print("  %s, %d inputs: candidate differs on %d (%.2f %%, x %d, y %d), at most %d, mean %.3f counts "
                  "over the differing; stick image differs on %d, stock fallback on %d (%.3f %%)"
                  % (label, len(inputs), cand_bad.sum(), 100.0 * cand_bad.mean(), (cand_diff[:, 0] != 0).sum(),
                     (cand_diff[:, 1] != 0).sum(), cand_diff.max(),
                     cand_diff[cand_bad].mean() if cand_bad.any() else 0, fast_bad.sum(), fallbacks,
                     100.0 * fallbacks / len(inputs)))
            check(not fast_bad.any(), "%s: stick image equals stock (%d differ, first %s)"
                  % (label, fast_bad.sum(), inputs[fast_bad][:3].tolist()))

    base, stick = Firmware("baseline"), Firmware(STICK_IMAGE)
    rng = np.random.default_rng(7)
    sample = rng.integers(0, 65536, size=(300, 3))
    stock_insns = [base.counted(base.left_stick, *map(int, s)) for s in sample]
    stick_insns = [stick.counted(stick.left_stick, *map(int, s)) for s in sample]
    stick.uc.mem_write(stick.sym["axis_data_left"], sample_bytes(*map(int, sample[0])))
    stick.call("get_left_stick", SCRATCH, SCRATCH + 2)
    cached = stick.counted(stick.call, "get_left_stick", SCRATCH, SCRATCH + 2)
    print("  get_left_stick over 300 random inputs: stock %d to %d, mean %.0f instructions; stick image %d to %d, "
          "mean %.0f (fallbacks included); unchanged sensor bytes (cache) %d"
          % (min(stock_insns), max(stock_insns), np.mean(stock_insns), min(stick_insns), max(stick_insns),
             np.mean(stick_insns), cached))

    print("bound of src/stick/stick_math.c")
    fast_angle, stock_angle, probe = angle_errors(stick, host)
    print("  sin and cos, all 65536 angles: |stock - fast| at most %.3e, |stock - exact| at most %.3e"
          % (fast_angle, stock_angle))
    fast_radius = 0.0
    for lo in range(0, 65536, 4096):
        fast_radius = max(fast_radius, host.radius_scan(lo, lo + 4096))
    print("  stick_radius_q30, all 2^32 (field_y, field_z != 32768): |fast - exact| at most %.3f / 2^30" % fast_radius)
    tilt_inputs = np.concatenate([rng.integers(0, 65536, size=(200000, 2)),
                                  np.stack([rng.integers(0, 4096, 100000),
                                            rng.integers(32768 - 512, 32769 + 512, 100000)], 1)])
    stock_radius = stock_radius_error(probe, host, tilt_inputs)
    print("  stock r against the exact curve, %d samples: at most %.3e (bound %.3e)"
          % (len(tilt_inputs), stock_radius, STOCK_RADIUS_BOUND))
    check(stock_radius <= STOCK_RADIUS_BOUND, "stock radius error within the analytic bound")
    # floors of the fixed-point product (2400) and of the bound product (1), two double roundings of the stock product
    need_radius = math.ceil(RANGE * (STOCK_RADIUS_BOUND + (fast_radius + 1) / Q30) * Q30) + RANGE + 2
    need_angle = math.ceil(RANGE * fast_angle * Q30) + 1
    have_radius, have_angle = source_bound("BOUND_RADIUS_Q30"), source_bound("BOUND_ANGLE_Q30")
    print("  BOUND_RADIUS_Q30 %d (needs %d), BOUND_ANGLE_Q30 %d (needs %d)"
          % (have_radius, need_radius, have_angle, need_angle))
    check(have_radius >= need_radius and have_angle >= need_angle, "bounds in stick_math.c cover the errors")
    print("%d failed" % len(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
