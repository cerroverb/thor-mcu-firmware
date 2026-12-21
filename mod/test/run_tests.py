"""Off-device tests of the modified Thor firmware in the Unicorn emulator, adapted from the Odin 3 decompile, mod/test.
Usage, from mod/: python3 -I test/run_tests.py

1. Unit tests: test/unit_tests.c (legacy decoder, boot record), built with the firmware's compiler, run here.
2. Image tests on out/*.bin with the symbols of work/*/thor.map. Peripherals are plain memory plus the few
   behaviours the code waits on (clock ready bits, USART flags and line errors, flash page erase, DMA
   completion, an instruction-count time base where a test asks for it) and a pin-level model of the two
   KTH57XX stick sensors on their bit-banged I2C buses (I2cSensor). The reset run stops at joystick_init and
   interrupts are run by calling their handlers.
3. Report path: instruction counts of one Thor report (stick read, double sin/atan stick math) and of the
   interrupt handlers, turned into a report rate estimate with the cycles per instruction calibrated on the
   measured stock Thor rate.
4. Stick read in real time: the bus phases of the stock read, the margins any faster read is held to.
Exit status 1 when a check fails.
"""
import bisect
import os
import random
import re
import struct
import subprocess
import sys
from collections import deque

from unicorn import UC_ARCH_ARM, UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_MODE_MCLASS, UC_MODE_THUMB, Uc
from unicorn.arm_const import (UC_ARM_REG_IPSR, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_PRIMASK, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_CPU_ARM_CORTEX_M0)

MOD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TC = os.environ.get("TOOLCHAIN", "/opt/odin3-mcu-matchcheck/toolchain") + "/ac6/6.18/bin"
CFLAGS = ["--target=arm-arm-none-eabi", "-mcpu=cortex-m0", "-Os", "-fshort-enums", "-fshort-wchar", "-g"]

FLASH_BASE, FLASH_SIZE = 0x08000000, 0x10000
APP_BASE, INFO_PAGE = 0x08002800, 0x08002400
SRAM_BASE, SRAM_SIZE = 0x20000000, 0x2000
BOOT_RECORD = 0x20001000
RETURN_MAGIC = 0x08000100           # inside the bootloader area, never executed by the image
DEVSIG_6K = 0x00060020              # 6 KB SRAM, 32 KB flash (ThorOS DESIGN.md section 1)

MEMORY_MAP = ((0, 0x1000), (FLASH_BASE, FLASH_SIZE), (SRAM_BASE, SRAM_SIZE), (0x1FFFF000, 0x1000),
              (0x40000000, 0x30000), (0x48000000, 0x2000), (0xE000E000, 0x1000))

RCU_CTL0, RCU_CFG0, RCU_RSTSCK = 0x40021000, 0x40021004, 0x40021024
FWDGT_CTL = 0x40003000
FMC_CTL, FMC_ADDR = 0x40022010, 0x40022014
USART0_STAT, USART1_CTL0, USART1_STAT, USART1_RDATA, USART1_TDATA = 0x4001381C, 0x40004400, 0x4000441C, 0x40004424, 0x40004428
USART0_TDATA, USART1_INTC, USART1_BAUD = 0x40013828, 0x40004420, 0x4000440C
STOCK_BAUD = 625        # USART BAUD value for 115200 at 72 MHz
USART_TBE, USART_TC, USART_RBNE, USART_FERR = 1 << 7, 1 << 6, 1 << 5, 1 << 1
GPIOA_CTL, GPIOA_ISTAT, GPIOA_BOP, GPIOA_BC = 0x48000000, 0x48000010, 0x48000018, 0x48000028
GPIOB_ISTAT = 0x48000410
# Change 8: port (0 A, 1 B) and pin of report key bits 0 to 15, as read_key reads them
KEY_PINS = ((0, 9), (0, 10), (1, 2), (0, 8), (0, 15), (1, 3), (0, 11), (0, 12),
            (0, 7), (1, 1), (1, 5), (1, 8), (0, 13), (0, 14), (1, 4), (1, 7))
KEY_PINS_A = sum(1 << pin for port, pin in KEY_PINS if port == 0)
TIMER2_DMAINTEN, TIMER2_INTF = 0x4000040C, 0x40000410
DMA_CH3CTL, DMA_CH3CNT, DMA_CH3MADDR = 0x40020044, 0x40020048, 0x40020050
NVIC_ISER, NVIC_IPR, SCB_AIRCR, SCB_SHPR3 = 0xE000E100, 0xE000E400, 0xE000ED0C, 0xE000ED20
USART1_IRQ = 28
SYSTICK_EXCEPTION = 15
PORRSTF, FWDGTRSTF = 1 << 27, 1 << 29

checks = 0
failures = []


def check(cond, what):
    global checks
    checks += 1
    if not cond:
        failures.append(what)
        print("  FAIL", what)


def read_symbols(map_path, sizes=None):
    syms = {}
    for line in open(map_path):
        m = re.match(r"\s+(\S+)\s+(0x[0-9a-f]{8})\s+(Thumb Code|Data|Number)\s+(\d+)", line)
        if m and m.group(1) not in syms:
            syms[m.group(1)] = int(m.group(2), 16)
            if sizes is not None:
                sizes[m.group(1)] = int(m.group(4))
    return syms


class I2cSensor:
    """One KTH57XX on one bit-banged bus, at pin level: START and STOP, address and data bytes on SCL rising
    edges, its own acknowledge and read data driven from SCL falling edges. Everything it sees is logged, so
    two images can be compared by the transactions on the wire."""

    def __init__(self, read_data, nack_byte=None, ready_us=0.0):
        self.read_data = list(read_data)
        # received byte it does not acknowledge; a value, because a STOP lies between the command and the read
        self.nack_byte = nack_byte
        # time after the falling edge that ends its read address acknowledge before it shifts out the first
        # byte; SCL edges before that are not counted and SDA stays low
        self.ready_us = ready_us
        self.busy_until = None
        self.t = 0.0
        self.log = []
        self.scl = self.sda = 1
        self.state = "idle"
        self.drive_low = False
        self.reset_byte()

    def reset_byte(self):
        self.bit = 0
        self.shift = 0

    def poll(self, t):
        """The first byte of a read is ready ready_us after the acknowledge of the read address."""
        self.t = t
        if self.state == "busy" and t >= self.busy_until:
            self.state, self.out = "read", self.read_data.pop(0) if self.read_data else 0xFF
            self.drive_low = not (self.out & 0x80)
            self.reset_byte()

    def update(self, scl, sda, t=0.0):
        self.poll(t)
        if self.state == "busy":
            self.scl, self.sda = scl, sda
            return
        if scl == self.scl and sda != self.sda and scl:
            if sda == 0:
                self.log.append(("start",))
                self.state, self.drive_low = "addr", False
            else:
                self.log.append(("stop",))
                self.state, self.drive_low = "idle", False
            self.reset_byte()
        elif scl != self.scl:
            if scl:
                self.rising(sda)
            else:
                self.falling()
        self.scl, self.sda = scl, sda

    def rising(self, sda):
        if self.state in ("addr", "write"):
            if self.bit < 8:
                self.shift = (self.shift << 1) | sda
        elif self.state == "read" and self.bit == 8:
            self.log.append(("read", self.out, "ack" if sda == 0 else "nack"))
            self.master_nack = sda == 1
        self.bit += 1

    def falling(self):
        if self.state in ("addr", "write") and self.bit == 8:
            ack = self.shift != self.nack_byte
            self.log.append(("byte", self.shift, "ack" if ack else "nack"))
            self.drive_low = ack
            if not ack:
                self.state = "ignore"
            elif self.state == "addr" and self.shift & 1:
                self.state = "read_start"
            else:
                self.state = "write"
        elif self.state in ("write", "read_start") and self.bit == 9:
            self.drive_low = False
            if self.state == "read_start" and self.ready_us:
                self.state, self.busy_until, self.drive_low = "busy", self.t + self.ready_us, True
                return
            if self.state == "read_start":
                self.state, self.out = "read", self.read_data.pop(0) if self.read_data else 0xFF
                self.drive_low = not (self.out & 0x80)
            self.reset_byte()
        elif self.state == "read":
            if self.bit < 8:
                self.drive_low = not ((self.out << self.bit) & 0x80)
            elif self.bit == 9:
                if self.master_nack:
                    self.state, self.drive_low = "ignore", False
                else:
                    self.out = self.read_data.pop(0) if self.read_data else 0xFF
                    self.drive_low = not (self.out & 0x80)
                self.bit = 0
                return
            else:
                self.drive_low = False


# (SCL pin, SDA pin) of the left and the right stick bus
I2C_PINS = ((0, 1), (4, 5))


class Line:
    """Real-time model of the host link for Mcu, in instructions executed (cycles_per_insn at 72 MHz). Host bytes
    arrive at their line times and raise the USART1 interrupt. USART1 keeps only the newest unread byte, as with
    usart_overrun_disable in uart1_config (RM: the new byte overwrites the unread one, no ORERR). DMA channel 3
    hands USART1 one byte per character time, TBE and TC follow the transmission, and the TC clear in INTC works.
    USART0 (debug output of printf) takes one character per character time at 115200. mcu_time_ms counts real
    milliseconds. With systick, SysTick_Handler runs every 100 us instead and keeps mcu_time_ms itself. Not
    modelled: the TIMER2 and ADC interrupts (about a fifth of the CPU, so the firmware runs a little faster here
    than on the device)."""

    def __init__(self, cycles_per_insn, systick=False):
        self.insns_per_cycle = 1.0 / cycles_per_insn
        self.ms_insns = 72000 * self.insns_per_cycle
        self.next_ms = self.ms_insns
        self.systick_insns = CORE_HZ / SYSTICK_HZ * self.insns_per_cycle if systick else None
        self.next_systick = self.systick_insns
        self.systick_due = False
        self.systick_longest = 0    # instructions of the longest SysTick_Handler run
        self.host = deque()         # (arrival time, byte) of bytes the host sent
        self.rdata = None           # unread byte in USART1 RDATA
        self.overwritten = 0        # received bytes lost because the next one arrived before RDATA was read
        self.tx_start = self.tx_end = 0.0
        self.tx_count = 0
        self.tc_cleared = -1.0
        self.debug_tbe_at = self.debug_free_at = 0.0
        self.debug = bytearray()
        self.sent = []              # (start time, frame) of every DMA transfer
        self.sent_from = []         # handler that started each of them, or "main"
        self.dma_busy_starts = 0    # DMA started while the frame before still had bytes to fetch
        self.dma_busy_writes = 0    # DMA buffer written while a transfer still had bytes to fetch
        self.in_irq = []            # handlers running, the preempted ones first
        self.stopping = False

    def char_insns(self, baud):
        return 10 * baud * self.insns_per_cycle

    def host_send(self, now, data, baud=STOCK_BAUD):
        """Queues host bytes back to back from now on (or after the bytes already queued)."""
        t = max(now, self.host[-1][0]) if self.host else now
        for b in data:
            t += self.char_insns(baud)
            self.host.append((t, b))

    def rx_update(self, now):
        while self.host and self.host[0][0] <= now:
            if self.rdata is not None:
                self.overwritten += 1
            self.rdata = self.host.popleft()[1]

    def rx_ready(self, now):
        return self.rdata is not None or (self.host and self.host[0][0] <= now)

    def tx_begin(self, now, count, baud):
        self.tx_start = max(now, self.tx_end)
        self.tx_count = count
        self.tx_end = self.tx_start + count * self.char_insns(baud)

    def dma_left(self, now, baud):
        if now < self.tx_start:
            return self.tx_count
        return max(0, self.tx_count - 1 - int((now - self.tx_start) / self.char_insns(baud)))

    def usart1_stat(self, now, baud):
        self.rx_update(now)
        v = 0
        if now >= self.tx_end - self.char_insns(baud):
            v |= USART_TBE
        if now >= self.tx_end > self.tc_cleared:
            v |= USART_TC
        if self.rdata is not None:
            v |= USART_RBNE
        return v

    def debug_write(self, now, ch):
        start = max(now, self.debug_free_at)
        self.debug_tbe_at = start
        self.debug_free_at = start + self.char_insns(STOCK_BAUD)
        self.debug.append(ch)


class Mcu:
    """One emulated MCU with persistent SRAM across resets."""

    def __init__(self, image_path, map_path):
        self.image = open(image_path, "rb").read()
        self.size = {}
        self.sym = read_symbols(map_path, self.size)
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M0)
        # page 0: the stock SystemInit writes 0x08000000 to the address held in VTOR (nvic_vector_table_set,
        # src/main/NOTES.md), which is 0 here
        for base, size in MEMORY_MAP:
            self.uc.mem_map(base, size)
        self.uc.mem_write(FLASH_BASE, b"\xfe\xe7" * ((INFO_PAGE - FLASH_BASE) // 2))  # bootloader: "b ."
        self.uc.mem_write(INFO_PAGE, struct.pack("<II", 0x5A5AA5A5, 10) + b"\x00" * 1016)  # "application valid"
        self.uc.mem_write(APP_BASE, self.image)
        self.uc.mem_write(0x1FFFF7E0, struct.pack("<I", DEVSIG_6K))
        self.flags = 0
        self.rx = []
        self.count = 0
        self.events = []
        self.tx = bytearray()
        self.dma_frames = []
        self.dma_left_reads = 0
        self.ferr_bytes = 0          # received bytes still to come with a framing error
        self.tc_stuck = False        # USART1 never reports transmission complete
        self.insns_per_ms = 0        # instruction-count time base for mcu_time_ms, 0 = off
        self.sensors = None
        self.odr = 0
        self.pin_events = []
        self.line = None             # Line model of the host link, None = the plain flags above
        self.now = 0                 # instructions since the Line model started
        self.total = 0               # instructions since construction, never reset
        self.cpi = None              # cycles per instruction of the real-time model (pin times), None = off
        self.rise_us = 0.0           # SDA rise time through the pull-up after the last driver lets go
        self.released_at = [None, None]
        self.keys_model = False      # key pins driven from key_schedule instead of the plain GPIO registers
        self.key_schedule = [(0, 0, 0)]  # (time in self.now, port A pins pressed, port B pins pressed), sorted
        self.uc.hook_add(UC_HOOK_CODE, self._code)
        self.uc.hook_add(UC_HOOK_MEM_READ, self._read)
        self.uc.hook_add(UC_HOOK_MEM_WRITE, self._write)
        self.primask_insn = self._find_primask_clear()

    def _find_primask_clear(self):
        """Address of "msr primask, r0" (f380 8810) in main."""
        main = self.sym["main"] & ~1
        pos = self.image.find(b"\x80\xf3\x10\x88", main - APP_BASE, main - APP_BASE + 120)
        return APP_BASE + pos if pos >= 0 else None

    def u32(self, addr):
        return struct.unpack("<I", self.uc.mem_read(addr, 4))[0]

    def w32(self, addr, value):
        self.uc.mem_write(addr, struct.pack("<I", value & 0xFFFFFFFF))

    def event(self, name, detail=0):
        self.events.append((self.count, name, detail))

    def _code(self, uc, address, size, user):
        self.count += 1
        self.total += 1
        if self.line:
            self._line_tick(uc)
        if address == self.primask_insn and uc.reg_read(UC_ARM_REG_R0) == 0:
            self.event("primask cleared")
        if self.insns_per_ms and self.count % self.insns_per_ms == 0:
            self.w32(self.sym["mcu_time_ms"], self.u32(self.sym["mcu_time_ms"]) + 1)

    def _line_tick(self, uc):
        line = self.line
        self.now += 1
        if line.systick_insns:
            if self.now >= line.next_systick:
                line.next_systick += line.systick_insns
                line.systick_due = True
        elif self.now >= line.next_ms:
            line.next_ms += line.ms_insns
            self.w32(self.sym["mcu_time_ms"], self.u32(self.sym["mcu_time_ms"]) + 1)
        if line.stopping or uc.reg_read(UC_ARM_REG_PRIMASK):
            return
        if not line.in_irq and (line.systick_due or line.rx_ready(self.now)) or \
                line.in_irq == ["SysTick_Handler"] and line.rx_ready(self.now) and self._usart1_preempts_systick():
            line.stopping = True
            uc.emu_stop()

    def _usart1_preempts_systick(self):
        """NVIC priority of USART1 (IPR byte) more urgent than the SysTick priority in SHPR3."""
        return self.uc.mem_read(NVIC_IPR + USART1_IRQ, 1)[0] >> 6 < self.u32(SCB_SHPR3) >> 30

    def _line_irq(self, handler, exception):
        """One interrupt between two instructions: entry with IPSR set, the handler, return."""
        line = self.line
        ctx = self.uc.context_save()
        line.in_irq.append(handler)
        start = self.now
        self.uc.reg_write(UC_ARM_REG_IPSR, exception)
        self.uc.reg_write(UC_ARM_REG_SP, (self.uc.reg_read(UC_ARM_REG_SP) - 64) & ~7)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_MAGIC | 1)
        self._line_run(handler, 2000000)
        self.uc.context_restore(ctx)
        line.in_irq.pop()
        if handler == "SysTick_Handler":
            line.systick_longest = max(line.systick_longest, self.now - start)

    def _line_irqs(self):
        """The interrupts due, SysTick first (lower exception number at the same priority), tail-chained. Inside
        SysTick only USART1, when its priority preempts."""
        line = self.line
        line.stopping = False
        while True:
            if line.systick_due and not line.in_irq:
                line.systick_due = False
                self._line_irq("SysTick_Handler", SYSTICK_EXCEPTION)
            elif line.rx_ready(self.now):
                self._line_irq("USART1_IRQHandler", 16 + USART1_IRQ)
            else:
                break

    def line_call(self, name, sp, limit=20000000):
        """Calls name with the Line model running: the USART1 interrupt comes whenever a byte is due."""
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_MAGIC | 1)
        self._line_run(name, limit)

    def _line_run(self, name, limit):
        """Runs name from its start to RETURN_MAGIC, taking the interrupts that come due on the way."""
        pc = self.sym[name] | 1
        start = self.now
        while True:
            self.uc.emu_start(pc, RETURN_MAGIC, count=limit)
            pc = self.uc.reg_read(UC_ARM_REG_PC)
            if pc == RETURN_MAGIC:
                return
            if not self.line.stopping or self.now - start >= limit:
                raise RuntimeError("%s did not return (pc 0x%08x)" % (name, pc))
            self._line_irqs()
            pc |= 1

    def now_us(self):
        return self.total * self.cpi / (CORE_HZ / 1e6) if self.cpi else 0.0

    def _track_release(self, ctl, t):
        """Remembers when each SDA line was let go by its last low driver, for the rise time."""
        for bus, ((_, sda), sensor) in enumerate(zip(I2C_PINS, self.sensors)):
            master_low = (ctl >> 2 * sda) & 3 == 1 and not (self.odr >> sda) & 1
            low = sensor.drive_low or master_low
            if low:
                self.released_at[bus] = None
            elif self.released_at[bus] is None:
                self.released_at[bus] = t

    def sensors_attach(self, sensors):
        """Both stick buses idle high, as kth_iic_gpio_init leaves them, with a sensor on each."""
        self.sensors = sensors
        self.odr = 0
        ctl = self.u32(GPIOA_CTL)
        for scl, sda in I2C_PINS:
            self.odr |= (1 << scl) | (1 << sda)
            ctl = (ctl & ~(3 << 2 * scl) & ~(3 << 2 * sda)) | (1 << 2 * scl) | (1 << 2 * sda)
        self.w32(GPIOA_CTL, ctl)
        self.pin_events = []
        self.released_at = [-1e9, -1e9]

    def bus_lines(self, ctl):
        lines = []
        for (scl, sda), sensor in zip(I2C_PINS, self.sensors):
            master_out = (ctl >> 2 * sda) & 3 == 1
            master_level = (self.odr >> sda) & 1 if master_out else 1
            lines.append(((self.odr >> scl) & 1, 0 if sensor.drive_low else master_level))
        return lines

    def pins_changed(self, ctl):
        t = self.now_us()
        for bus in range(2):
            for _ in range(2):      # a sensor that answers an edge changes SDA, which it then sees too
                scl, sda = self.bus_lines(ctl)[bus]
                sensor = self.sensors[bus]
                if (scl, sda) == (sensor.scl, sensor.sda):
                    break
                self.pin_events.append((bus, scl, sda, t))
                sensor.update(scl, sda, t)
        self._track_release(ctl, t)

    def keys_at(self):
        """Port A and port B key pins pressed (held low) at self.now."""
        i = bisect.bisect_right(self.key_schedule, (self.now, 1 << 32, 1 << 32)) - 1
        return self.key_schedule[i][1:]

    def _read(self, uc, access, address, size, value, user):
        if self.line and self._line_read(address):
            return
        if self.keys_model and address == GPIOB_ISTAT:
            self.w32(address, 0xFFFF & ~self.keys_at()[1])
            return
        if address == RCU_CTL0:
            self.w32(address, self.u32(address) | (1 << 1) | (1 << 17) | (1 << 25))
        elif address == RCU_CFG0:
            v = self.u32(address)
            self.w32(address, (v & ~0xC) | ((v & 3) << 2))
        elif address == RCU_RSTSCK:
            self.w32(address, self.flags)
        elif address in (USART0_STAT, USART1_STAT):
            v = USART_TBE | USART_TC
            if address == USART1_STAT and self.tc_stuck:
                v = USART_TBE
            if address == USART1_STAT and self.rx:
                v |= USART_RBNE
                if self.ferr_bytes:
                    v |= USART_FERR
            self.w32(address, v)
        elif address == USART1_RDATA and self.rx:
            self.w32(address, self.rx.pop(0))
            self.ferr_bytes = max(0, self.ferr_bytes - 1)
        elif address == GPIOA_ISTAT and self.sensors:
            t, ctl = self.now_us(), self.u32(GPIOA_CTL)
            for sensor in self.sensors:
                sensor.poll(t)
            self._track_release(ctl, t)
            v = self.odr
            for bus, ((_, sda), (_, sda_level)) in enumerate(zip(I2C_PINS, self.bus_lines(ctl))):
                if sda_level and t - self.released_at[bus] < self.rise_us:
                    sda_level = 0       # still rising through the pull-up
                v = (v & ~(1 << sda)) | (sda_level << sda)
            if self.keys_model:
                v = (v | KEY_PINS_A) & ~self.keys_at()[0]
            self.w32(address, v)
        elif address == GPIOA_ISTAT and self.keys_model:
            self.w32(address, 0xFFFF & ~self.keys_at()[0])
        elif address == DMA_CH3CNT and self.dma_left_reads:
            self.dma_left_reads -= 1
            self.w32(address, self.dma_left_reads)

    def _line_read(self, address):
        line, now, baud = self.line, self.now, self.u32(USART1_BAUD)
        if address == USART1_STAT:
            self.w32(address, line.usart1_stat(now, baud))
        elif address == USART1_RDATA:
            line.rx_update(now)
            self.w32(address, line.rdata if line.rdata is not None else 0)
            line.rdata = None
        elif address == USART1_INTC:
            self.w32(address, 0)
        elif address == USART0_STAT:
            self.w32(address, (USART_TBE if now >= line.debug_tbe_at else 0) |
                     (USART_TC if now >= line.debug_free_at else 0))
        elif address == DMA_CH3CNT:
            self.w32(address, line.dma_left(now, baud))
        else:
            return False
        return True

    def _line_write(self, address, value):
        line, now, baud = self.line, self.now, self.u32(USART1_BAUD)
        if address == USART1_INTC and value & USART_TC:
            line.tc_cleared = now
        elif address == USART0_TDATA:
            line.debug_write(now, value & 0xFF)
        elif address == USART1_TDATA:
            self.tx.append(value & 0xFF)
            line.tx_begin(now, 1, baud)
        elif address == DMA_CH3CTL and value & 1 and not self.u32(DMA_CH3CTL) & 1:
            count = self.u32(DMA_CH3CNT)
            frame = bytes(self.uc.mem_read(self.u32(DMA_CH3MADDR), count))
            self.dma_frames.append(frame)
            if line.dma_left(now, baud):
                line.dma_busy_starts += 1
            line.tx_begin(now, count, baud)
            line.sent.append((line.tx_start, frame))
            line.sent_from.append(line.in_irq[-1] if line.in_irq else "main")
        elif address == USART1_BAUD:
            self.event("baud", value)
        else:
            return False
        return True

    def _write(self, uc, access, address, size, value, user):
        if self.line and 0 <= address - self.sym["usart1_dma_tx_buffer"] < self.size["usart1_dma_tx_buffer"] and \
                self.line.dma_left(self.now, self.u32(USART1_BAUD)):
            self.line.dma_busy_writes += 1
        if self.line and self._line_write(address, value):
            return
        if address == RCU_RSTSCK and value & (1 << 24):
            self.flags = 0
        elif address == FWDGT_CTL:
            self.event("fwdgt key", value)
        elif address == FMC_CTL and value & (1 << 6) and not self.u32(FMC_CTL) & (1 << 6):
            page = self.u32(FMC_ADDR) & ~0x3FF
            self.uc.mem_write(page, b"\xff" * 1024)
            self.event("flash erase", page)
        elif FLASH_BASE <= address < FLASH_BASE + FLASH_SIZE:
            self.event("flash store", address)
        elif address == SCB_AIRCR and value == 0x05FA0004:
            self.event("system reset")
            uc.emu_stop()
        elif address == NVIC_ISER and value & (1 << USART1_IRQ):
            self.event("usart1 irq enabled")
        elif address == USART1_CTL0 and value & 1:
            self.event("usart1 enabled")
        elif address == USART1_TDATA:
            self.tx.append(value & 0xFF)
        elif address == USART1_BAUD:
            self.event("baud", value)
        elif self.sensors and address in (GPIOA_BOP, GPIOA_BC):
            if address == GPIOA_BOP:
                self.odr = (self.odr | (value & 0xFFFF)) & ~(value >> 16)
            else:
                self.odr &= ~(value & 0xFFFF)
            self.pins_changed(self.u32(GPIOA_CTL))
        elif self.sensors and address == GPIOA_CTL:
            self.pins_changed(value)
        elif address == DMA_CH3CTL and value & 1:
            self.event("dma start")
            count = self.u32(DMA_CH3CNT)
            self.dma_frames.append(bytes(self.uc.mem_read(self.u32(DMA_CH3MADDR), count)))
            self.w32(DMA_CH3CNT, 0)     # the transfer completes at once unless a test holds it

    def power_on(self):
        """SRAM holds arbitrary values at power-on."""
        self.uc.mem_write(SRAM_BASE, bytes((i * 151 + 7) & 0xFF for i in range(SRAM_SIZE)))
        self.flags = PORRSTF

    def bootloader_reset(self, flags):
        """The stock bootloader runs between resets and zero-fills the first 4 KB (seen on the Thor)."""
        self.uc.mem_write(SRAM_BASE, b"\x00" * 4096)
        self.flags = flags

    def run_reset(self, stop_symbol="joystick_init", limit=3000000):
        sp, pc = struct.unpack_from("<II", self.image, 0)
        self.count = 0
        self.events = []
        self.uc.reg_write(UC_ARM_REG_PRIMASK, 0)
        self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.uc.emu_start(pc, self.sym[stop_symbol] & ~1, count=limit)
        return self.uc.reg_read(UC_ARM_REG_PC)

    def call(self, name, *args, sp=None):
        regs = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)
        for reg, value in zip(regs, args):
            self.uc.reg_write(reg, value)
        if sp is not None:
            self.uc.reg_write(UC_ARM_REG_SP, sp)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN_MAGIC | 1)
        self.count = 0
        self.events = []
        self.uc.emu_start(self.sym[name] | 1, RETURN_MAGIC, count=2000000)
        return self.uc.reg_read(UC_ARM_REG_R0)

    def irq_bytes(self, data, sp):
        """One USART1 interrupt per received byte. Stops after a system reset."""
        for b in data:
            self.rx.append(b)
            self.call("USART1_IRQHandler", sp=sp)
            if any(e[1] == "system reset" for e in self.events):
                return True
        return False

    def first(self, name):
        for count, ev, detail in self.events:
            if ev == name:
                return count, detail
        return None

    def snapshot(self):
        return (self.uc.context_save(), bytes(self.uc.mem_read(SRAM_BASE, SRAM_SIZE)),
                bytes(self.uc.mem_read(0x40000000, 0x30000)), bytes(self.uc.mem_read(INFO_PAGE, 1024)))

    def restore(self, snap):
        ctx, sram, periph, info = snap
        self.uc.context_restore(ctx)
        self.uc.mem_write(SRAM_BASE, sram)
        self.uc.mem_write(0x40000000, periph)
        self.uc.mem_write(INFO_PAGE, info)
        self.rx = []
        self.tx = bytearray()
        self.dma_frames = []
        self.ferr_bytes = 0
        self.tc_stuck = False
        self.insns_per_ms = 0
        self.sensors = None
        self.line = None


def frame(seq, cmd, data):
    body = bytes([seq, cmd, len(data) & 0xFF, len(data) >> 8]) + bytes(data)
    x = 0
    for b in body:
        x ^= b
    return b"\xa5\xd3\x5a\x3d" + body + bytes([x])


def test_image(name, sources, defines, entry, keep=()):
    """sources built with the firmware's compiler and microlib at the application address, loaded in a bare Unicorn
    (flash and SRAM only). Returns the Uc and the symbols."""
    work = os.path.join(MOD, "work", name)
    os.makedirs(work, exist_ok=True)
    objs = []
    for src in sources:
        obj = os.path.join(work, os.path.basename(src)[:-2] + ".o")
        subprocess.run([TC + "/armclang"] + CFLAGS + defines + ["-c", os.path.join(MOD, src), "-o", obj], check=True)
        objs.append(obj)
    axf = os.path.join(work, "unit.axf")
    subprocess.run([TC + "/armlink", "--cpu=Cortex-M0", "--library_type=microlib", "--ro_base=0x08002800",
                    "--rw_base=0x20000000", "--entry=" + entry, "--map", "--symbols", "--list=" + work + "/unit.map",
                    "-o", axf] + ["--keep=" + k for k in keep] + objs, check=True, stdout=subprocess.DEVNULL)
    subprocess.run([TC + "/fromelf", "--bin", "-o", work + "/unit.bin", axf], check=True)
    image = open(work + "/unit.bin", "rb").read()
    sym = read_symbols(work + "/unit.map")
    uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
    uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_M0)
    uc.mem_map(FLASH_BASE, FLASH_SIZE)
    uc.mem_map(SRAM_BASE, SRAM_SIZE)
    uc.mem_write(APP_BASE, image)
    return uc, sym


def run_unit_tests(name, defines):
    print("unit tests (test/unit_tests.c), %s" % name)
    uc, sym = test_image("unit-" + name, ("test/unit_tests.c", "src/recovery/legacy_rx.c", "src/recovery/boot_record.c"),
                         defines, "test_main")
    result = SRAM_BASE + 0x1800
    uc.mem_write(result, b"\x00" * 72)
    uc.reg_write(UC_ARM_REG_R0, result)
    uc.reg_write(UC_ARM_REG_SP, SRAM_BASE + 0x1F00)
    uc.reg_write(UC_ARM_REG_LR, RETURN_MAGIC | 1)
    uc.emu_start(sym["test_main"] | 1, RETURN_MAGIC, count=20000000)
    n, failed = struct.unpack("<II", uc.mem_read(result, 8))
    lines = struct.unpack("<16I", uc.mem_read(result + 8, 64))[:min(failed, 16)]
    check(n > 0 and failed == 0, "unit tests %s: %d checks, %d failed, lines %s" % (name, n, failed, list(lines)))
    print("  %d checks, %d failed" % (n, failed))


def test_reset_path(mcu, label):
    print("reset path, %s" % label)
    mcu.power_on()
    pc = mcu.run_reset()
    check(pc == mcu.sym["joystick_init"] & ~1, "reached joystick_init (pc 0x%08x)" % pc)
    wd = mcu.first("fwdgt key")
    keys = [d for _, ev, d in mcu.events if ev == "fwdgt key"]
    check(keys[:2] == [0xCCCC, 0x5555] and 0xAAAA in keys, "watchdog started (keys %s)" % [hex(k) for k in keys])
    link = mcu.first("usart1 irq enabled")
    prim = mcu.first("primask cleared")
    check(wd is not None and link is not None and prim is not None and wd[0] < link[0] < prim[0],
          "watchdog before link, link before interrupts on")
    check(mcu.uc.reg_read(UC_ARM_REG_PRIMASK) == 0, "interrupts enabled at joystick_init")
    check(mcu.first("flash erase") is None, "no flash write on a normal boot")
    print("  instructions from reset: watchdog started %d, USART1 interrupt enabled %d, interrupts on %d, "
          "joystick_init %d" % (wd[0], link[0], prim[0], mcu.count))
    rec = struct.unpack("<9I", mcu.uc.mem_read(BOOT_RECORD, 36))
    check(rec[0] == 0x54474E49 and rec[1] == 0 and rec[5] == 1 and rec[6] == 1,
          "boot record after power-on: magic, 0 failures, boot 1, link pending (%s)" % [hex(v) for v in rec])
    return prim[0]


def test_upgrade_request(mcu, snap, sp):
    print("0xE9 in the receive interrupt")
    mcu.restore(snap)
    request = frame(1, 0x01, [0xE9])
    reset = mcu.irq_bytes(request[:-1], sp)
    check(not reset, "no action before the checksum byte")
    mcu.rx.append(request[-1])
    mcu.call("USART1_IRQHandler", sp=sp)
    erase = mcu.first("flash erase")
    rst = mcu.first("system reset")
    check(erase is not None and erase[1] == INFO_PAGE, "info page erased")
    check(rst is not None and erase[0] < rst[0], "then system reset")
    check(bytes(mcu.uc.mem_read(INFO_PAGE, 1024)) == b"\xff" * 1024, "info page blank")
    check(bytes(mcu.uc.mem_read(APP_BASE, len(mcu.image))) == mcu.image and mcu.first("flash store") is None,
          "application untouched")
    print("  instructions in the interrupt of the last byte: erase %d, reset %d" % (erase[0], rst[0]))

    cases = [
        ("bad checksum", frame(2, 0x01, [0xE9])[:-1] + b"\x00", False),
        ("other sub-command", frame(2, 0x01, [0x02]), False),
        ("other command byte", frame(2, 0x02, [0xE9]), False),
        ("0xE9 with extra data", frame(3, 0x01, [0xE9, 0x00, 0x01]), True),
        ("after noise and a broken header", b"\x00\xa5\xa5\xd3\x5a\x00" + frame(4, 0x01, [0xE9]), True),
        ("after a full report-size frame", frame(5, 0x01, [0x05] + [0] * 8) + frame(6, 0x01, [0xE9]), True),
    ]
    for name, data, expect in cases:
        mcu.restore(snap)
        got = mcu.irq_bytes(data, sp)
        check(got == expect and (mcu.first("flash erase") is not None) == expect,
              "%s: bootloader entry %s" % (name, "expected" if expect else "not expected"))


def test_escalation(image, mapf):
    print("failed-boot escalation")
    for label, flags in (("watchdog resets", FWDGTRSTF), ("resets without flags, host never heard", 0)):
        mcu = Mcu(image, mapf)
        mcu.power_on()
        mcu.run_reset()
        erased_at = None
        for boot in range(2, 12):
            mcu.bootloader_reset(flags)
            mcu.run_reset()
            if mcu.first("flash erase"):
                erased_at = boot
                check(mcu.first("system reset") is not None and mcu.first("fwdgt key") is None,
                      "%s: erase and reset before the watchdog and SystemInit" % label)
                print("  %s: info page erased on boot %d after %d instructions" % (label, boot, mcu.first("flash erase")[0]))
                break
        check(erased_at == 7, "%s: bootloader on the 6th failed boot after power-on (got boot %s)" % (label, erased_at))

    mcu = Mcu(image, mapf)
    mcu.power_on()
    mcu.run_reset()
    sp = mcu.uc.reg_read(UC_ARM_REG_SP) - 64
    healthy = True
    for boot in range(2, 12):
        mcu.irq_bytes(frame(boot, 0x01, [0x01]), sp)
        mcu.call("recovery_poll", sp=sp)
        mcu.bootloader_reset(0)
        mcu.run_reset()
        healthy &= mcu.first("flash erase") is None
    check(healthy, "host heard every boot: 10 resets without escalation")

    mcu = Mcu(image, mapf)
    mcu.power_on()
    mcu.run_reset()
    for boot in range(5):
        mcu.bootloader_reset(FWDGTRSTF)
        mcu.run_reset()
    mcu.power_on()
    mcu.run_reset()
    rec = struct.unpack("<8I", mcu.uc.mem_read(BOOT_RECORD, 32))
    check(rec[1] == 0 and mcu.first("flash erase") is None, "power-on clears 5 failed boots")

    print("fault handler")
    sp = mcu.uc.reg_read(UC_ARM_REG_SP) - 64
    frame_addr = sp - 32
    mcu.uc.mem_write(frame_addr, struct.pack("<8I", 0, 0, 0, 0, 0, 0x08005001, 0x08004000, 0x01000000))
    mcu.uc.reg_write(UC_ARM_REG_SP, frame_addr)
    mcu.call("HardFault_Handler")
    rec = struct.unpack("<8I", mcu.uc.mem_read(BOOT_RECORD, 32))
    check(mcu.first("system reset") is not None, "HardFault resets")
    check(rec[2] == 1 and rec[3] == 0x08004000 and rec[4] == 0x08005001, "fault PC and LR recorded")
    mcu.bootloader_reset(0)
    mcu.run_reset()
    rec = struct.unpack("<8I", mcu.uc.mem_read(BOOT_RECORD, 32))
    check(rec[1] == 1, "next boot counts the fault as a failed boot")


def test_poll(mcu, snap, sp):
    print("main loop part: watchdog feed and receive timeout")
    ms = mcu.sym["mcu_time_ms"]
    mcu.restore(snap)
    mcu.w32(ms, 5)
    mcu.call("recovery_poll", sp=sp)
    first = [d for _, e, d in mcu.events if e == "fwdgt key"]
    mcu.call("recovery_poll", sp=sp)
    second = [d for _, e, d in mcu.events if e == "fwdgt key"]
    mcu.w32(ms, 6)
    mcu.call("recovery_poll", sp=sp)
    third = [d for _, e, d in mcu.events if e == "fwdgt key"]
    check(first == [0xAAAA] and second == [] and third == [0xAAAA], "fed once per time base step")
    mcu.w32(ms, 6)
    mcu.call("delay_ms", 0, sp=sp)
    check([d for _, e, d in mcu.events if e == "fwdgt key"] == [], "delay_ms feeds only when the time base moved")

    mcu.restore(snap)
    mcu.irq_bytes(frame(1, 0x01, [0xF0]), sp)
    mcu.call("recovery_poll", sp=sp)
    reply = mcu.dma_frames[0] if mcu.dma_frames else bytes(mcu.tx)
    check(len(reply) == 26 and reply[5] == 0x01 and reply[8] == 0xF0, "status reply frame: %s" % reply.hex())
    if len(reply) == 26:
        count, failed, present, flags, pc, lr = struct.unpack_from("<HBBIII", reply, 9)
        check((count, failed, present, flags) == (1, 0, 1, PORRSTF), "status after power-on: boot 1, 0 failures, "
              "record present, power-on flag (%d %d %d 0x%08x)" % (count, failed, present, flags))

    for label, data, now, expect in (("bytes, no valid frame, 29.999 s", b"\x55\x00", 29999, False),
                                     ("bytes, no valid frame, 30 s", b"\x55\x00", 30000, True),
                                     ("quiet line, 60 s", b"", 60000, False),
                                     ("valid frame heard, 60 s", frame(1, 0x01, [0x01]), 60000, False)):
        mcu.restore(snap)
        mcu.irq_bytes(data, sp)
        mcu.w32(ms, now)
        mcu.call("recovery_poll", sp=sp)
        check((mcu.first("flash erase") is not None) == expect, "receive timeout, %s: bootloader %s"
              % (label, "expected" if expect else "not expected"))


def wire_frames(mcu, snap, sp, use_dma):
    """The frames of three senders, as bytes on the wire."""
    out = []
    report = mcu.sym["joystick_report"]
    for length in (14, 26):
        mcu.restore(snap)
        mcu.uc.mem_write(report, bytes(range(0x30, 0x30 + 26)))
        mcu.call("sendCmdBuf", 2, report, length, sp=sp)
        out.append(mcu.dma_frames[0] if use_dma else bytes(mcu.tx))
    mcu.restore(snap)
    mcu.uc.mem_write(mcu.sym["mcu_fw_version"], b"V10.09.001.01 2025-09-05 10:35:50\x00")
    mcu.call("processWaitingData", 0x02, sp=sp)
    out.append(mcu.dma_frames[0] if use_dma else bytes(mcu.tx))
    return out


def test_tx_dma(base, dma_images):
    print("report path by DMA: wire bytes against the polled stock path")
    base.power_on()
    base.run_reset()
    sp = base.uc.reg_read(UC_ARM_REG_SP) - 64
    stock = wire_frames(base, base.snapshot(), sp, False)
    print("  frame sizes %s" % [len(f) for f in stock])
    check([len(f) for f in stock[:2]] == [23, 35], "report frames are 23 and 35 bytes")
    for label, dma in dma_images:
        dma.power_on()
        dma.run_reset()
        sp = dma.uc.reg_read(UC_ARM_REG_SP) - 64
        frames = wire_frames(dma, dma.snapshot(), sp, True)
        for i, (a, b) in enumerate(zip(stock, frames)):
            check(a == b and len(a) > 9, "%s: frame %d identical (%d bytes): %s" % (label, i, len(a), a.hex()))

    dma = dma_images[0][1]
    sp = dma.uc.reg_read(UC_ARM_REG_SP) - 64
    snap = dma.snapshot()
    dma.restore(snap)
    report = dma.sym["joystick_report"]
    dma.call("sendCmdBuf", 2, report, 14, sp=sp)
    dma.w32(DMA_CH3CTL, dma.u32(DMA_CH3CTL) | 1)
    dma.w32(DMA_CH3CNT, 10)
    dma.dma_left_reads = 10        # the previous frame still has bytes to go
    dma.dma_frames = []
    dma.call("sendCmdBuf", 2, report, 14, sp=sp)
    check(len(dma.dma_frames) == 1 and dma.dma_left_reads == 0, "a new frame waits for the previous one")
    dma.restore(snap)
    dma.w32(DMA_CH3CTL, dma.u32(DMA_CH3CTL) | 1)
    dma.dma_left_reads = 20
    dma.call("uart1_tx_wait", 8, sp=sp)
    check(dma.dma_left_reads == 8, "uart1_tx_wait(8) returns with 8 bytes left")


# Change 3: rate -> USART1 BAUD value at 72 MHz, as usart_baudrate_set rounds it
LINK_RATES = {230400: 313, 460800: 156, 921600: 78, 1000000: 72}
INSNS_PER_MS = 500      # time base for the waits of the link speed switch (instruction count, not real time)


def link_request(seq, rate):
    return frame(seq, 0x01, [0xF1] + list(struct.pack("<I", rate)))


def bauds(mcu):
    return [d for _, e, d in mcu.events if e == "baud"]


def link_switch(mcu, snap, sp, rate):
    """Request, answer and switch. Returns the reply frame and mcu_time_ms after the switch."""
    mcu.restore(snap)
    mcu.insns_per_ms = INSNS_PER_MS
    mcu.irq_bytes(link_request(1, rate), sp)
    mcu.call("link_speed_poll", sp=sp)
    mcu.insns_per_ms = 0
    return (mcu.dma_frames[-1] if mcu.dma_frames else b""), mcu.u32(mcu.sym["mcu_time_ms"])


def reply_ok(reply, status, rate):
    return len(reply) == 15 and reply[5:14] == bytes([0x01, 6, 0, 0xF1, status]) + struct.pack("<I", rate)


def poll_at(mcu, sp, now):
    mcu.w32(mcu.sym["mcu_time_ms"], now)
    mcu.call("link_speed_poll", sp=sp)


def report_sent(mcu, sp):
    """True when joystick_process puts a report frame on the line."""
    mcu.uc.mem_write(mcu.sym["send_report_enable"], b"\x01")
    mcu.sensors_attach(tuple(I2cSensor(data) for data in STICK_DATA))
    mcu.dma_frames, mcu.tx = [], bytearray()
    mcu.call("joystick_process", sp=sp)
    return bool(mcu.dma_frames or mcu.tx)


def check_quiet_switch(mcu, snap, sp):
    """No report between the switch reply and the host's first frame at the new rate (the Thor's UART hands
    a reply over only after an idle gap), reports again after the confirmation and after the fallback."""
    _, t0 = link_switch(mcu, snap, sp, 1000000)
    state = mcu.snapshot()
    check(not report_sent(mcu, sp), "no report while the switch waits for the host")
    mcu.restore(state)
    mcu.irq_bytes(frame(2, 0x01, [0x02]), sp)
    poll_at(mcu, sp, t0 + 1)
    check(report_sent(mcu, sp), "reports again after the host's frame at the new rate")
    mcu.restore(state)
    poll_at(mcu, sp, t0 + 201)
    check(report_sent(mcu, sp), "reports again after the fallback to 115200")


def test_link_speed(mcu, snap, sp, label):
    print("link speed (change 3), %s" % label)
    mcu.restore(snap)
    for rate, brr in LINK_RATES.items():
        reply, t0 = link_switch(mcu, snap, sp, rate)
        check(reply_ok(reply, 0, rate), "%d: OK reply at the old rate: %s" % (rate, reply.hex()))
        dma, baud = mcu.first("dma start"), mcu.first("baud")
        check(bauds(mcu) == [brr] and dma and baud and dma[0] < baud[0],
              "%d: BAUD %s written after the reply (expected %d)" % (rate, bauds(mcu), brr))
        state = mcu.snapshot()
        poll_at(mcu, sp, t0 + 200)
        check(bauds(mcu) == [], "%d: no fallback 200 ms after the switch" % rate)
        poll_at(mcu, sp, t0 + 201)
        check(bauds(mcu) == [STOCK_BAUD], "%d: back to 115200 when no frame came within 200 ms" % rate)
        mcu.restore(state)
        mcu.irq_bytes(frame(2, 0x01, [0x02]), sp)
        poll_at(mcu, sp, t0 + 1)
        poll_at(mcu, sp, t0 + 1000)
        check(bauds(mcu) == [], "%d: a valid frame at the new rate keeps it" % rate)
        committed = mcu.snapshot()
        check(mcu.irq_bytes(frame(3, 0x01, [0xE9]), sp) and mcu.first("flash erase")[1] == INFO_PAGE,
              "%d: 0xE9 enters the bootloader at the new rate" % rate)
        mcu.restore(state)
        check(mcu.irq_bytes(frame(3, 0x01, [0xE9]), sp), "%d: 0xE9 enters the bootloader during the 200 ms" % rate)
        mcu.restore(committed)
        for n in range(4):
            mcu.rx.append(0x00)
            mcu.ferr_bytes = 1
            mcu.call("USART1_IRQHandler", sp=sp)
            mcu.call("link_speed_poll", sp=sp)
            check(bauds(mcu) == ([STOCK_BAUD] if n == 3 else []),
                  "%d: line error %d: %s" % (rate, n + 1, "back to 115200" if n == 3 else "rate kept"))
        check(mcu.irq_bytes(frame(4, 0x01, [0xE9]), sp), "%d: 0xE9 enters the bootloader after the fallback" % rate)

    check_quiet_switch(mcu, snap, sp)
    reply, _ = link_switch(mcu, snap, sp, 1000000)
    mcu.irq_bytes(frame(2, 0x01, [0x02]), sp)
    mcu.call("link_speed_poll", sp=sp)
    for burst in range(2):
        mcu.ferr_bytes = 3
        mcu.irq_bytes(b"\x00\x00\x00", sp)
        mcu.call("link_speed_poll", sp=sp)
        mcu.irq_bytes(frame(5 + burst, 0x01, [0x02]), sp)
        mcu.call("link_speed_poll", sp=sp)
    check(bauds(mcu) == [], "3 line errors, a valid frame, 3 line errors: rate kept")

    mcu.restore(snap)
    mcu.ferr_bytes = 10
    mcu.irq_bytes(b"\x00" * 10, sp)
    mcu.call("link_speed_poll", sp=sp)
    check(bauds(mcu) == [], "at 115200 line errors change nothing")

    for name, rate in (("57600", 57600), ("2000000", 2000000), ("0", 0)):
        reply, _ = link_switch(mcu, snap, sp, rate)
        check(reply_ok(reply, 1, rate) and bauds(mcu) == [], "rate %s refused, rate unchanged" % name)
    reply, _ = link_switch(mcu, snap, sp, 115200)
    check(reply_ok(reply, 0, 115200) and bauds(mcu) == [STOCK_BAUD], "115200 accepted (the way back)")
    poll_at(mcu, sp, 100000)
    check(bauds(mcu) == [], "115200 needs no commit")

    mcu.restore(snap)
    mcu.irq_bytes(frame(1, 0x01, [0xF1, 0x40, 0x42]), sp)
    mcu.call("link_speed_poll", sp=sp)
    check(not mcu.dma_frames and bauds(mcu) == [], "a request without 4 rate bytes is ignored")

    mcu.restore(snap)
    mcu.tc_stuck = True
    mcu.insns_per_ms = INSNS_PER_MS
    mcu.irq_bytes(link_request(1, 1000000), sp)
    mcu.call("link_speed_poll", sp=sp)
    check(len(mcu.dma_frames) == 1 and bauds(mcu) == [], "reply never completes: no switch")


# KTH57XX answers of one sample: status, T, angle word, field y word, field z word (big endian). Synthetic values that
# sweep the tilt (atan argument 0 to about 6) and the angle, because the soft-float trig cost depends on its input.
def sensor_sample(angle, field_y, field_z):
    return [0x00, 0x12, 0x34] + list(struct.pack(">HHH", angle, field_y, field_z))


STICK_SAMPLES = [sensor_sample(a, y, z) for a, y, z in
                 ((0x0000, 0x0000, 0x9000), (0x1234, 0x0100, 0x9000), (0x4000, 0x0800, 0x9000), (0x8000, 0x1000, 0x9000),
                  (0xA000, 0x2000, 0x8800), (0xC000, 0x3000, 0x8400), (0xE000, 0x7000, 0x8200), (0xFFF0, 0x7FFF, 0x8100))]
I2C_LEFT, I2C_RIGHT = STICK_SAMPLES[1], STICK_SAMPLES[2]
# Sticks at rest: small tilt at angles spread over the turn (the real rest bytes of the Thor sensors are not known).
STICK_STILL = [sensor_sample(0x0800 + k * 0x1F3B, 0x0080, 0x9000) for k in range(8)]


def main_loop_insns(mcu, sp):
    """Instructions of one main loop pass outside joystick_process (no flags due, empty queue)."""
    total = 0
    for name, args in (("recovery_poll", ()), ("link_speed_poll", ()), ("waiting_queue_process", ()),
                       ("Timer_GetFlag", (0x04,)), ("Timer_GetFlag", (0x40,)), ("Timer_GetFlag", (0x80,))):
        if name in mcu.sym:
            mcu.call(name, *args, sp=sp)
            total += mcu.count
    return total


# What the driver (patch 1326) sent on the Ultra on 2026-12-20 (docs/device-tests/2026-12-20-step3-linkspeed-dmesg.txt):
# set_parameter (debounce 6, report period 0, sequence 1, not in the byte log because the link speed step had not
# taken the link yet) and right behind it the link speed request for 1000000, byte for byte from the log.
DRIVER_SET_PAR = frame(1, 0x01, [0x05, 0x01] + list(struct.pack(">ii", 6, 0)))
DRIVER_LINK_REQUEST = bytes.fromhex("a5d35a3d02010500f140420f00fa")
STREAM_MS = 10          # reports stream this long before the host sends
REPLY_WINDOW_MS = 100   # MCU_LINK_REPLY_TIMEOUT_MS of the driver


def report_setup(mcu):
    """After reset, the sensor address KTH57XXInitial sets (A1 = A0 = 0) and set_parameter (debounce 6, report period
    0) as the driver sends it."""
    mcu.power_on()
    mcu.run_reset()
    mcu.keys_model = True
    sp = mcu.uc.reg_read(UC_ARM_REG_SP) - 64
    mcu.uc.mem_write(mcu.sym["chip_addr"], bytes([0x68 << 1]))
    mcu.irq_bytes(DRIVER_SET_PAR, sp)
    mcu.call("waiting_queue_process", sp=sp)
    return sp


def report_parts(mcu, sp, left, right):
    """Instructions of one report (joystick_process) and of its parts, with the sensors answering left and right."""
    report = mcu.sym["joystick_report"]
    mcu.sensors_attach((I2cSensor(left), I2cSensor(right)))
    mcu.dma_frames, mcu.tx = [], bytearray()
    state = mcu.snapshot()
    mcu.call("joystick_process", sp=sp)
    parts = {"joystick_process": mcu.count, "frame": mcu.dma_frames[-1] if mcu.dma_frames else bytes(mcu.tx),
             "transactions": [x.log for x in mcu.sensors]}
    mcu.restore(state)
    mcu.sensors_attach((I2cSensor(left), I2cSensor(right)))
    mcu.call("read_axis_data", sp=sp)
    parts["read_axis_data"] = mcu.count
    parts["axis_data"] = (bytes(mcu.uc.mem_read(mcu.sym["axis_data_left"], 9)),
                          bytes(mcu.uc.mem_read(mcu.sym["axis_data_right"], 9)))
    mcu.call("get_left_stick", report + 6, report + 8, sp=sp)
    parts["get_left_stick"] = mcu.count
    mcu.call("get_right_stick", report + 10, report + 12, sp=sp)
    parts["get_right_stick"] = mcu.count
    mcu.restore(state)
    return parts


def unchanged_report_insns(mcu, sp, left, right):
    """Instructions of a report whose sensor bytes equal those of the report before it."""
    mcu.sensors_attach((I2cSensor(left * 2), I2cSensor(right * 2)))
    mcu.dma_frames, mcu.tx = [], bytearray()
    state = mcu.snapshot()
    mcu.call("joystick_process", sp=sp)
    mcu.call("joystick_process", sp=sp)
    insns = mcu.count
    mcu.restore(state)
    return insns


I2C_CASES = (("both sensors answer", None, None),
             ("left sensor does not acknowledge its address", 0xD0, None),
             ("right sensor does not acknowledge 0x4F", None, 0x4F),
             ("left sensor does not acknowledge the read address", 0xD1, None))


def measure_read(mcu, nack_left, nack_right):
    """KTH57XXDataRead_syn (command 0x4F with STOP, then the 9-byte read on both buses) against two sensors."""
    sp = report_setup(mcu)
    sensors = (I2cSensor(I2C_LEFT, nack_left), I2cSensor(I2C_RIGHT, nack_right))
    mcu.uc.mem_write(mcu.sym["axis_data_left"], b"\xee" * 9)
    mcu.uc.mem_write(mcu.sym["axis_data_right"], b"\xee" * 9)
    mcu.sensors_attach(sensors)
    ret = mcu.call("KTH57XXDataRead_syn", sp=sp)
    data = (bytes(mcu.uc.mem_read(mcu.sym["axis_data_left"], 9)), bytes(mcu.uc.mem_read(mcu.sym["axis_data_right"], 9)))
    return ret, [x.log for x in sensors], data, mcu.count


def test_stick_read_transactions(base, variants):
    print("stick read: transactions on both buses against the stock path, also when a sensor does not acknowledge")
    for label, nack_left, nack_right in I2C_CASES:
        stock = measure_read(base, nack_left, nack_right)
        for name, mcu in variants:
            mod = measure_read(mcu, nack_left, nack_right)
            check(stock[:3] == mod[:3], "%s, %s: same result, same transactions, same data (returns %d/%d, data %s/%s)"
                  % (name, label, stock[0], mod[0], [d.hex() for d in stock[2]], [d.hex() for d in mod[2]]))
        print("  %s: %d instructions in every image" % (label, stock[3]))


# Stick read in real time (Mcu.cpi): instruction times without interrupts (they only lengthen phases), a pull-up rise
# time on SDA, and a sensor that needs ready_us after the acknowledge of its read address before it shifts out its
# first byte (what broke the Odin 3 step 4, the Odin 3 decompile, mod/README.md). The stock read works on the Thor
# (docs/device-tests/2026-12-20-thor-stock-report-rate.md), so its phases are ones the Thor sensors accept.
STICK_DATA = (bytes(I2C_LEFT), bytes(I2C_RIGHT))


def stick_read_real_time(mcu, cpi, ready_us, rise_us=0.0):
    """KTH57XXDataRead_syn with the real-time model. Returns the 9 bytes of each stick and the pin events."""
    sp = report_setup(mcu)
    mcu.sensors_attach(tuple(I2cSensor(data, ready_us=ready_us) for data in STICK_DATA))
    mcu.cpi, mcu.rise_us = cpi, rise_us
    mcu.call("KTH57XXDataRead_syn", sp=sp)
    mcu.cpi = None
    data = (bytes(mcu.uc.mem_read(mcu.sym["axis_data_left"], 9)), bytes(mcu.uc.mem_read(mcu.sym["axis_data_right"], 9)))
    return data, list(mcu.pin_events)


def clock_kind(read, index):
    """Kind of the index-th SCL pulse after a START: 9 per byte, the address byte first."""
    byte, bit = divmod(index, 9)
    data = read and byte > 0
    if bit == 8:
        return "master acknowledge" if data else "sensor acknowledge"
    if bit or byte == 0:
        return "read bit" if data else "write bit"
    if not read:
        return "first bit after the address acknowledge"
    return "first data bit after the read address acknowledge" if byte == 1 else "first bit after a master acknowledge"


def bus_phases(events, bus):
    """Phases of one bus in us by kind: SCL high and the SCL low before it per clock kind (the low before the first
    bit of a byte is the wait after the acknowledge before it), START hold, STOP setup and the bus free time."""
    phases = {}

    def note(kind, us):
        phases.setdefault(kind, []).append(us)

    scl, sda = 1, 1
    fall = start = stop = rise = None
    read, index = False, 0
    for _, new_scl, new_sda, t in (e for e in events if e[0] == bus):
        if new_scl == scl == 1 and new_sda != sda:
            if new_sda == 0:
                if stop is not None:
                    note("bus free (STOP to START)", t - stop)
                start, rise, index, read = t, None, 0, False
            else:
                note("STOP setup (SCL rise to SDA rise)", t - rise)
                if fall is not None:
                    note("low before STOP", rise - fall)
                stop = t
        elif new_scl != scl:
            if new_scl:
                rise = t
                if index == 7:
                    read = bool(new_sda)    # the R/W bit of the address byte
            else:
                if index == 0 and rise is None:
                    note("START hold (SDA fall to SCL fall)", t - start)
                else:
                    kind = clock_kind(read, index)
                    note(kind + ", SCL high", t - rise)
                    note(kind + ", SCL low before", rise - fall)
                    index += 1
                fall, rise = t, None
        scl, sda = new_scl, new_sda
    return phases


READ_START = "first data bit after the read address acknowledge, SCL low before"


def read_start_gaps(events):
    """Per bus, from the SCL fall that ends the acknowledge of the read address to the first data clock."""
    return [bus_phases(events, bus)[READ_START][0] for bus in (0, 1)]


def bisect_limit(reads_right, hi):
    """Largest value (to 0.05) for which reads_right(value) holds, when it holds for every smaller value."""
    lo = 0.0
    while hi - lo > 0.05:
        mid = (lo + hi) / 2
        if reads_right(mid):
            lo = mid
        else:
            hi = mid
    return lo


def tolerances(mcu, cpi):
    """Largest sensor ready time (SDA rise 0) and largest SDA rise time (sensor ready at once) at which the image
    still reads the sensor bytes."""
    ready = bisect_limit(lambda t: stick_read_real_time(mcu, cpi, t)[0] == STICK_DATA, 60.0)
    rise = bisect_limit(lambda t: stick_read_real_time(mcu, cpi, 0.0, rise_us=t)[0] == STICK_DATA, 10.0)
    return ready, rise


def shortest_phases(events):
    """Per kind: shortest phase on the left and the right bus, count and total time on the left bus, in us."""
    phases = [bus_phases(events, bus) for bus in (0, 1)]
    return {kind: (min(phases[0][kind]), min(phases[1][kind]), len(phases[0][kind]), sum(phases[0][kind]))
            for kind in phases[0]}


def test_stick_read_real_time(cpis, base, variants):
    """The stock read's bus phases on the Thor (the margins every faster read is held to) and that no mod image
    changes them."""
    print("stick read in real time (no interrupts, SDA rise 0, sensor ready at once): bus phases of the stock read")
    for label, cpi in cpis:
        data, events = stick_read_real_time(base, cpi, 0.0)
        stock = shortest_phases(events)
        gaps = read_start_gaps(events)
        ready, rise = tolerances(base, cpi)
        check(data == STICK_DATA, "stock, %.2f cycles per instruction: sensor bytes read" % cpi)
        print("  %s, %.2f cycles per instruction: read %.0f us, read address acknowledge to first data clock "
              "%.1f/%.1f us, reads correctly up to a sensor ready time of %.2f us and an SDA rise time of %.2f us"
              % (label, cpi, events[-1][3] - events[0][3], gaps[0], gaps[1], ready, rise))
        check(min(gaps) - 0.5 <= ready <= min(gaps), "%.2f: the ready time tolerated is the shorter gap" % cpi)
        print("    %-70s %13s %5s %9s" % ("phase", "shortest us", "count", "total us"))
        for kind in sorted(stock):
            left, right, count, total = stock[kind]
            print("    %-70s %6.2f/%6.2f %5d %9.1f" % (kind, left, right, count, total))
        for name, mcu in variants:
            data, events = stick_read_real_time(mcu, cpi, 0.0)
            phases = shortest_phases(events)
            same = phases.keys() == stock.keys() and all(
                phases[k][2] == stock[k][2] and all(abs(phases[k][i] - stock[k][i]) < 0.01 for i in (0, 1, 3))
                for k in stock)
            check(data == STICK_DATA and same,
                  "%s, %.2f cycles per instruction: the stock read with the stock bus phases" % (name, cpi))


def irq_insns(mcu):
    """Instructions per call of the handlers that run all the time: TIMER2 (ADC trigger), ADC end of
    conversion (mean over the 128-sample cycle) and SysTick."""
    mcu.power_on()
    mcu.run_reset()
    sp = mcu.uc.reg_read(UC_ARM_REG_SP) - 64
    mcu.w32(TIMER2_DMAINTEN, 1)
    mcu.w32(TIMER2_INTF, 1)
    mcu.call("TIMER2_IRQHandler", sp=sp)
    timer2 = mcu.count
    adc = 0
    for _ in range(128):
        mcu.call("ADC_CMP_IRQHandler", sp=sp)
        adc += mcu.count
    for _ in range(2 * KEY_LOCK_SAMPLES + 4):     # change 8 takes the reset pin levels as a key change first
        mcu.call("SysTick_Handler", sp=sp)
    systick = 0
    for _ in range(2):
        mcu.call("SysTick_Handler", sp=sp)
        systick += mcu.count
    return timer2, adc / 128.0, systick / 2.0


# TIMER2 update 72 MHz / (prescaler + 1) / (period + 1) as timer_config sets it, at most one ADC scan per 53 us, SysTick
# 10 kHz, Cortex-M0 exception entry and return 16 cycles each (the Odin 3 decompile, mod, same handlers on the Thor).
CORE_HZ = 72e6
ADC_SCAN_S = 53e-6
SYSTICK_HZ = 10000.0
TIMER2_PSC, TIMER2_CAR = 0x40000428, 0x4000042C
IRQ_OVERHEAD_CYCLES = 32
# Stock Thor report rate with the driver's report_rate counter at 115200: 214, 215, 215 per second
# (docs/device-tests/2026-12-20-thor-stock-report-rate.md). Assumed with the sticks at rest (STICK_STILL).
DEVICE_RATE_STOCK = 215.0
MATCH_115200 = 0.03     # the calibrated model must give the measured stock rate within 3 %
# Odin 3 calibration on three Ultra rates at 115200 (the Odin 3 decompile, mod/README.md, Report rate), as a cross-check.
ODIN3_CPI = 1.78
# The 1 s debug line "E:main(134) C<ms> S1 D6 F1" and CR LF on USART0, about 31 characters, polled, kept in every image.
DEBUG_LINE_S = 31 * 10 / 115200.0
FRAME_BYTES = 23
LEAD_BYTES = 8          # MOD_TX_LEAD_BYTES


def irq_rates(mcu):
    """TIMER2, ADC end of conversion and SysTick interrupts per second for this image."""
    mcu.power_on()
    mcu.run_reset()
    mcu.call("timer_config", sp=mcu.uc.reg_read(UC_ARM_REG_SP) - 64)
    timer2 = CORE_HZ / ((mcu.u32(TIMER2_PSC) + 1) * (mcu.u32(TIMER2_CAR) + 1))
    return timer2, min(timer2, 1 / ADC_SCAN_S), SYSTICK_HZ


def irq_load(cpi, irqs, rates):
    return sum(rate * (n * cpi + IRQ_OVERHEAD_CYCLES) / CORE_HZ for rate, n in zip(rates, irqs))


def cpu_time(insns, cpi, load):
    return insns * cpi / CORE_HZ / (1 - load)


def report_period(rate, jp_s, rest_s, lead_bytes):
    """Report gap with the frame sent by DMA: the stick read starts when lead_bytes of the previous frame are
    left, or when the rest of the loop is done, and the next frame starts after it."""
    byte_s = 10.0 / rate
    line_s = 23 * byte_s
    return max(line_s, max(rest_s, line_s - lead_bytes * byte_s) + jp_s)


def stock_rate(jp, rest, cpi, load):
    """Stock path: write_frame polls TBE, so 21 of the 23 bytes at 115200 add line time to the CPU work."""
    return (1 - DEBUG_LINE_S) / (cpu_time(jp + rest, cpi, load) + 21 * 10 / 115200.0)


def dma_rate(jp, rest, cpi, load, baud):
    period = report_period(baud, cpu_time(jp, cpi, load), cpu_time(rest, cpi, load), LEAD_BYTES)
    return (1 - DEBUG_LINE_S) / period


def solve_cpi(rate_of_cpi, target):
    """Cycles per instruction at which rate_of_cpi gives target (rate_of_cpi falls with the cpi)."""
    lo, hi = 0.5, 6.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if rate_of_cpi(mid) > target:
            lo = mid
        else:
            hi = mid
    return lo


class ReportPath:
    """Instruction counts of one image for the report rate estimate: reports with moving sticks (STICK_SAMPLES) and
    with sticks at rest (STICK_STILL), the rest of the loop pass, and a report with unchanged sensor bytes."""

    def __init__(self, name, mcu, path):
        self.name, self.path = name, path      # path: "polled" (stock write_frame), "dma" (change 2), "link" (change 3)
        sp = report_setup(mcu)
        self.moving = [report_parts(mcu, sp, left, right) for left, right in
                       zip(STICK_SAMPLES, STICK_SAMPLES[1:] + STICK_SAMPLES[:1])]
        self.still = [report_parts(mcu, sp, left, right) for left, right in
                      zip(STICK_STILL, STICK_STILL[1:] + STICK_STILL[:1])]
        self.rest = main_loop_insns(mcu, sp)
        self.unchanged = unchanged_report_insns(mcu, sp, STICK_STILL[0], STICK_STILL[1])

    def mean(self, parts, name="joystick_process"):
        return sum(p[name] for p in parts) / len(parts)

    def per_second(self, jp, cpi, load, baud=115200):
        if self.path == "polled":
            return stock_rate(jp, self.rest, cpi, load)
        return dma_rate(jp, self.rest, cpi, load, baud)


def test_report_timing(base, mods):
    """One Thor report: the same frame and sensor transactions from the stock and each mod image, instruction counts
    of the report and of its parts, the cycles per instruction calibrated on the measured stock rate, and the report
    rate estimate per image. Change 7 (step 4) must give the stock frame."""
    print("report path timing (instruction counts, calibrated on the measured stock rate)")
    irqs = irq_insns(base)
    rates = irq_rates(mods[0][1])
    row_irqs = [irqs] + [irq_insns(mcu) for _, mcu, _ in mods]
    rows = [ReportPath("stock", base, "polled")] + [ReportPath(name, mcu, path) for name, mcu, path in mods]
    stock = rows[0]
    for row in rows[1:]:
        for kind, a_parts, b_parts in (("moving", stock.moving, row.moving), ("still", stock.still, row.still)):
            for i, (a, b) in enumerate(zip(a_parts, b_parts)):
                check(len(a["frame"]) == FRAME_BYTES and a["frame"][5:-1] == b["frame"][5:-1],
                      "%s sample %d: %s sends the stock 23-byte report: %s" % (kind, i, row.name, b["frame"].hex()))
                check(a["transactions"] == b["transactions"],
                      "%s sample %d: %s, same sensor transactions as stock" % (kind, i, row.name))
    parts = rows[-1].moving[0]
    check(parts["axis_data"] == (bytes(STICK_SAMPLES[0]), bytes(STICK_SAMPLES[1])),
          "read_axis_data stores the 9 sensor bytes of each stick")
    log = parts["transactions"][0]
    check(log[:3] == [("start",), ("byte", 0xD0, "ack"), ("byte", 0x4F, "ack")] and ("byte", 0xD1, "ack") in log
          and sum(1 for e in log if e[0] == "read") == 9,
          "stick sample: command 0x4F to 0xD0, then 9 bytes read from 0xD1 (%s)" % log[:5])
    print("  interrupts: TIMER2 %d, ADC %.0f (mean of 128), SysTick %.1f instructions (%s with the image's own "
          "SysTick); TIMER2 %.0f/s, ADC %.0f/s" % (irqs[0], irqs[1], irqs[2], ", ".join(
              "%s %.1f" % (row.name, r[2]) for row, r in zip(rows[1:], row_irqs[1:])), rates[0], rates[1]))

    def stock_still(cpi):
        return stock.per_second(stock.mean(stock.still), cpi, irq_load(cpi, irqs, rates))

    cpi = solve_cpi(stock_still, DEVICE_RATE_STOCK)
    load = irq_load(cpi, irqs, rates)
    model = stock_still(cpi)
    check(abs(model / DEVICE_RATE_STOCK - 1) <= MATCH_115200,
          "stock at 115200: model %.0f/s, device %.0f/s" % (model, DEVICE_RATE_STOCK))
    print("  %.2f cycles per instruction fits the stock %.0f/s at 115200 (sticks at rest), interrupt load %.0f %%; "
          "the Odin 3 calibration %.2f would give %.0f/s, with moving sticks the stock model gives %.0f/s"
          % (cpi, DEVICE_RATE_STOCK, load * 100, ODIN3_CPI, stock_still(ODIN3_CPI),
             stock.per_second(stock.mean(stock.moving), cpi, load)))
    names = ("joystick_process", "read_axis_data", "get_left_stick", "get_right_stick")
    for row, r in zip(rows, row_irqs):
        row_load = irq_load(cpi, r, rates)
        print("  %s: rest of the loop pass %d instructions, report with unchanged sensor bytes %d" % (row.name, row.rest,
                                                                                                    row.unchanged))
        for kind, parts in (("moving", row.moving), ("still", row.still)):
            for n in names:
                lo, hi = min(p[n] for p in parts), max(p[n] for p in parts)
                print("    %-6s %-16s %6d to %6d, mean %7.0f instructions, %4.0f to %4.0f us"
                      % (kind, n, lo, hi, row.mean(parts, n), lo * cpi / 72, hi * cpi / 72))
        for baud in (115200, 460800, 1000000) if row.path == "link" else (115200,):
            moving = row.per_second(row.mean(row.moving), cpi, row_load, baud)
            slowest = row.per_second(max(p["joystick_process"] for p in row.moving), cpi, row_load, baud)
            still = row.per_second(row.mean(row.still), cpi, row_load, baud)
            unchanged = row.per_second(row.unchanged, cpi, row_load, baud)
            print("    %7d: moving %4.0f/s (slowest sample %4.0f/s), still %4.0f/s, unchanged sensor bytes %4.0f/s"
                  % (baud, moving, slowest, still, unchanged))
    check(rows[-1].mean(rows[-1].moving) < stock.mean(stock.moving) / 2,
          "%s: less than half the instructions per report of stock" % rows[-1].name)
    return cpi


def main_loop_pass(mcu, sp):
    """One pass of the main loop of main.c at report period 0 (the timer flag branches are never due here)."""
    for name in ("recovery_poll", "link_speed_poll", "joystick_process", "waiting_queue_process"):
        mcu.line_call(name, sp)


def stream_and_send(mcu, cpi, host_bytes):
    """Reports streaming by DMA at 115200, then host_bytes on the line at 115200. Returns the link speed reply
    (or None) and the time from the first host byte to the BAUD write, in ms."""
    sp = report_setup(mcu)
    mcu.sensors_attach((I2cSensor(I2C_LEFT * 10000), I2cSensor(I2C_RIGHT * 10000)))
    mcu.line, mcu.now, mcu.events = Line(cpi), 0, []
    while mcu.now < STREAM_MS * mcu.line.ms_insns:
        main_loop_pass(mcu, sp)
    sent_at = mcu.now
    mcu.line.host_send(sent_at, host_bytes)
    reply = None
    while reply is None and mcu.now < sent_at + REPLY_WINDOW_MS * mcu.line.ms_insns:
        main_loop_pass(mcu, sp)
        reply = next((f for _, f in mcu.line.sent if len(f) > 8 and f[5] == 0x01 and f[8] == 0xF1), None)
    while reply is not None and not bauds(mcu) and mcu.now < sent_at + REPLY_WINDOW_MS * mcu.line.ms_insns:
        main_loop_pass(mcu, sp)
    baud = next(((c - sent_at) / mcu.line.ms_insns for c, e, _ in mcu.events if e == "baud"), None)
    return reply, baud


def test_link_request_while_streaming(label, image, mapf, cpi):
    print("link speed request while reports stream (USART1 interrupt, DMA and main loop in real time), %s" % label)
    for case, host_bytes in (("the request alone", DRIVER_LINK_REQUEST),
                             ("set_parameter, then the request back to back (the driver's sequence)",
                              DRIVER_SET_PAR + DRIVER_LINK_REQUEST)):
        mcu = Mcu(image, mapf)
        reply, baud = stream_and_send(mcu, cpi, host_bytes)
        line = mcu.line
        reports = sum(1 for _, f in line.sent if f[5] == 0x02)
        print("  %s: %d reports, %d host bytes overwritten unread, BAUD written %s ms after the first byte, "
              "debug output %r" % (case, reports, line.overwritten, "%.1f" % baud if baud is not None else "never",
                                   bytes(line.debug)))
        check(reports >= STREAM_MS * 1000 // 2500, "%s: reports streamed (%d)" % (case, reports))
        check(line.overwritten == 0, "%s: no host byte lost in USART1 (%d overwritten)" % (case, line.overwritten))
        check(reply is not None and reply_ok(reply, 0, 1000000),
              "%s: OK reply for 1000000 within %d ms (%s)" % (case, REPLY_WINDOW_MS, reply.hex() if reply else None))
        check(bauds(mcu) == [LINK_RATES[1000000]] and baud is not None,
              "%s: BAUD %s after %s ms" % (case, bauds(mcu), "%.1f" % baud if baud is not None else "-"))


def test_adc_trigger_and_debug_line(images):
    """Every image keeps the stock TIMER2 period (an ADC trigger every 11 us), the 1 s debug line and the acknowledge
    debug line, so the interrupt load and the debug time of the calibration are the same in every image."""
    print("ADC trigger period, the 1 s debug line and the acknowledge debug line, kept in every image")
    for name, image, mapf in images:
        mcu = Mcu(image, mapf)
        mcu.power_on()
        mcu.run_reset()
        mcu.call("timer_config", sp=mcu.uc.reg_read(UC_ARM_REG_SP) - 64)
        psc, car = mcu.u32(TIMER2_PSC), mcu.u32(TIMER2_CAR)
        check(psc == 71 and car == 10, "%s: TIMER2 prescaler %d, period %d, an ADC trigger every %d us"
              % (name, psc, car, car + 1))
        check(b"C%d S%d D%d F%d" in mcu.image and b"iic getack error" in mcu.image,
              "%s: 1 s debug line and acknowledge debug line kept" % name)


# Change 8 (MOD_KEY_FAST): keys sampled on every second SysTick tick, eager debounce, the key frame sent from SysTick
KEY_LOCK_SAMPLES = 25
KEY_LOCK_US = KEY_LOCK_SAMPLES * 200
FAST_BAUD = LINK_RATES[1000000]
KEY_GAP_MS = (6.0, 9.0)     # between the edges of the latency runs, longer than the 5 ms lock
LATENCY_EDGES = 80
# worst press to line of change 8: a sample period, a tick, the frame in flight and the key frame (us)
KEY_WORST_US = 200 + 100 + 2 * 230 + 40
STORM_KEYS = (0, 2, 7, 11)  # dpad up (PA9), dpad left (PB2), south (PA12), start (PB8)
STORM_MS = 80.0
BOUNCE_MS = 4.5             # longest contact bounce of the storm, inside the lock
EDGE_GAP_MS = (5.4, 12.0)   # first contacts of two edges of one key: the lock and a sample apart, at least


def key_pins(bits):
    """Port A and port B pin masks of the report key bits."""
    pressed = [0, 0]
    for bit in range(16):
        if bits >> bit & 1:
            port, pin = KEY_PINS[bit]
            pressed[port] |= 1 << pin
    return tuple(pressed)


def frame_keys(f):
    return f[8] | f[9] << 8


def test_key_sampling(base, mcu):
    """SysTick_Handler called directly: the key map against the stock read_key, the eager debounce, and when SysTick
    sends a key frame."""
    print("change 8: key sampling, debounce and the key frame in SysTick")
    for m in (base, mcu):
        m.power_on()
        m.run_reset()
    sp_base, sp = base.uc.reg_read(UC_ARM_REG_SP) - 64, mcu.uc.reg_read(UC_ARM_REG_SP) - 64
    check(mcu._usart1_preempts_systick() and not base._usart1_preempts_systick(),
          "SysTick below USART1 in priority (stock: the same), so a key frame never holds up a received byte")
    snap = mcu.snapshot()
    debounced = mcu.sym["keys_debounced"]

    def keys():
        return struct.unpack("<H", mcu.uc.mem_read(debounced, 2))[0]

    def sample(bits, ticks=2):
        mcu.key_schedule = [(0,) + key_pins(bits)]
        for _ in range(ticks):
            mcu.call("SysTick_Handler", sp=sp)

    def fresh():
        mcu.restore(snap)
        mcu.keys_model = True
        sample(0, 2 * KEY_LOCK_SAMPLES + 4)

    same = True
    for bit in range(16):
        base.keys_model = True
        base.key_schedule = [(0,) + key_pins(1 << bit)]
        base.call("read_key", sp=sp_base)
        stock = struct.unpack("<H", base.uc.mem_read(base.sym["joystick_report"], 2))[0]
        fresh()
        sample(1 << bit)
        same &= stock == 1 << bit and keys() == stock
    check(same, "every key pin gives the report bit of the stock read_key")
    fresh()
    sample(0xFFFF)
    check(keys() == 0xFFFF, "all 16 keys at once")

    fresh()
    sample(1, ticks=1)
    first = keys()
    sample(1, ticks=1)
    check(first == 0 and keys() == 1, "a sample on every second tick, a press taken on its first sample")
    held = True
    for n in range(KEY_LOCK_SAMPLES):
        sample(n & 1)           # bounce on every sample of the lock
        held &= keys() == 1
    check(held, "bounce inside the %d-sample lock ignored" % KEY_LOCK_SAMPLES)
    sample(0)
    check(keys() == 0, "release taken on the first sample after the lock")
    fresh()
    sample(1)
    sample(1 | 4)
    check(keys() == 5, "a second key inside the first key's lock is taken at once")
    for _ in range(KEY_LOCK_SAMPLES - 1):
        sample(4)
    still = keys()
    sample(4)
    check(still == 5 and keys() == 4, "the lock is per key: the first key's release after its own lock")

    fresh()
    report = mcu.sym["joystick_report"]
    mcu.uc.mem_write(report, bytes(range(0x30, 0x30 + 14)))
    mcu.call("key_frame_window_open", sp=sp)
    mcu.call("key_report_send", sp=sp)
    main = mcu.dma_frames[-1]
    check(main == frame(main[4], 0x02, bytes(2) + bytes(range(0x32, 0x30 + 14))),
          "main report: stock frame, debounced keys, joystick_report sticks and triggers: %s" % main.hex())
    mcu.dma_frames = []
    sample(0x8001)
    check(not mcu.dma_frames, "no key frame while the main loop has the window closed")
    mcu.call("key_frame_window_open", sp=sp)
    mcu.w32(DMA_CH3CTL, mcu.u32(DMA_CH3CTL) | 1)
    mcu.w32(DMA_CH3CNT, 5)
    sample(0x8001, 1)
    check(not mcu.dma_frames, "no key frame while the DMA still has bytes of a frame")
    mcu.w32(DMA_CH3CNT, 0)
    sample(0x8001, 1)
    key = mcu.dma_frames[-1] if mcu.dma_frames else b""
    check(len(mcu.dma_frames) == 1 and key == frame((main[4] % 255) + 1, 0x02, b"\x01\x80" + main[10:22]),
          "key frame on the next tick: next sequence number, new keys, last sticks, checksum: %s" % key.hex())
    sample(0x8001, 4)
    check(len(mcu.dma_frames) == 1, "one key frame per change")
    mcu.uc.mem_write(mcu.sym["uart_frame_mute"], b"\x01")
    sample(0x8003, 4)
    check(len(mcu.dma_frames) == 1, "no key frame while the host muted the link")


def run_keys(image, mapf, cpi, still, schedule, host=(), tail_ms=3.0):
    """Reports streaming at 1000000 with SysTick running and the key pins following schedule, until tail_ms after
    its last edge."""
    mcu = Mcu(image, mapf)
    sp = report_setup(mcu)
    mcu.w32(USART1_BAUD, FAST_BAUD)
    line = Line(cpi, systick=True)
    reports = int(schedule[-1][0] / line.ms_insns + tail_ms) * 2 + 20
    if still:
        data = (STICK_STILL[0] * reports, STICK_STILL[1] * reports)
    else:
        data = tuple(sum((STICK_SAMPLES[(i + k) % 8] for i in range(reports)), []) for k in (0, 1))
    mcu.sensors_attach(tuple(I2cSensor(d) for d in data))
    mcu.line, mcu.now, mcu.events = line, 0, []
    mcu.key_schedule = schedule
    for t, data in host:
        line.host_send(t, data, FAST_BAUD)
    end = schedule[-1][0] + tail_ms * line.ms_insns
    while mcu.now < end:
        main_loop_pass(mcu, sp)
    return mcu


def latency_schedule(ms_insns, seed):
    """Press and release of one random key, edges KEY_GAP_MS apart at random times."""
    rng = random.Random(seed)
    t, schedule, edges = 3.0, [(0, 0, 0)], []
    for n in range(LATENCY_EDGES):
        t += rng.uniform(*KEY_GAP_MS)
        bit = rng.randrange(16) if n % 2 == 0 else edges[-1][1]
        value = 1 - n % 2
        schedule.append((t * ms_insns,) + key_pins(value << bit))
        edges.append((t * ms_insns, bit, value))
    return schedule, edges


def edge_latencies(mcu, edges):
    """Per edge, the time from the pin change to the last byte of the first report frame that carries it, and the
    number of later frames before the next edge that show the old state again."""
    line = mcu.line
    char = line.char_insns(FAST_BAUD)
    frames = [(t0, f) for t0, f in line.sent if f[5] == 0x02]
    out, repeats = [], 0
    for (t, bit, value), nxt in zip(edges, [e[0] for e in edges[1:]] + [float("inf")]):
        hit = None
        for t0, f in frames:
            if t0 < t:
                continue
            if t0 >= nxt:
                break
            k = frame_keys(f) >> bit & 1
            if hit is None and k == value:
                hit = t0 + len(f) * char
            elif hit is not None and k != value:
                repeats += 1
        out.append(None if hit is None else (hit - t) / line.insns_per_cycle / 72.0)
    return out, repeats


def main_rate(mcu):
    """Report frames of the main loop per second, from the first to the last."""
    line = mcu.line
    starts = [t for (t, f), src in zip(line.sent, line.sent_from) if f[5] == 0x02 and src == "main"]
    return (len(starts) - 1) / ((starts[-1] - starts[0]) / line.insns_per_cycle / CORE_HZ)


def stream_ok(line):
    """Every frame on the line well formed, sequence numbers in order, SysTick frames carry the last sticks."""
    bad, prev_seq, prev_report = [], None, None
    for (t, f), src in zip(line.sent, line.sent_from):
        x = 0
        for b in f[4:-1]:
            x ^= b
        if f[:4] != b"\xa5\xd3\x5a\x3d" or len(f) != (f[6] | f[7] << 8) + 9 or x != f[-1]:
            bad.append(("frame", f.hex()))
        if prev_seq is not None and f[4] != prev_seq % 255 + 1:
            bad.append(("seq", prev_seq, f[4]))
        prev_seq = f[4]
        if src == "SysTick_Handler" and (f[5] != 0x02 or prev_report is None or f[10:22] != prev_report[10:22]
                                         or frame_keys(f) == frame_keys(prev_report)):
            bad.append(("key frame", f.hex()))
        if f[5] == 0x02:
            prev_report = f
    return bad


def us(values):
    v = sorted(values)
    return "min %.0f, median %.0f, max %.0f, mean %.0f us" % (v[0], v[len(v) // 2], v[-1], sum(v) / len(v))


def test_key_latency(cpi, old, new):
    """Pin change to the last byte of the report that carries it, at 1000000 with SysTick running, for random edge
    times, step 4 (keys read right before each report) against step 5 (change 8)."""
    print("change 8: key latency at 1000000, %.2f cycles per instruction (SysTick modelled, TIMER2 and ADC not)" % cpi)
    for still in (False, True):
        results = {}
        for label, image, mapf in (old, new):
            ms_insns = Line(cpi).ms_insns
            schedule, edges = latency_schedule(ms_insns, 8 + still)
            mcu = run_keys(image, mapf, cpi, still, schedule)
            lat, repeats = edge_latencies(mcu, edges)
            got = [v for v in lat if v is not None]
            results[label] = got
            line = mcu.line
            check(len(got) == len(edges) and repeats == 0, "%s, sticks %s: every edge reported once (%d of %d, %d "
                  "repeats)" % (label, "still" if still else "moving", len(got), len(edges), repeats))
            check(line.dma_busy_starts == 0 and line.dma_busy_writes == 0 and not stream_ok(line),
                  "%s: frames whole and in sequence, no DMA start or buffer write while a frame is fetched" % label)
            print("  sticks %s, %s: %d edges, press to line %s; reports %.0f/s from the main loop, %d key frames, "
                  "longest SysTick %.1f us" % ("still" if still else "moving", label, len(got), us(got), main_rate(mcu),
                                              line.sent_from.count("SysTick_Handler"),
                                              line.systick_longest / line.insns_per_cycle / 72.0))
        a, b = results[old[0]], results[new[0]]
        check(max(b) < KEY_WORST_US and sum(b) / len(b) < sum(a) / len(a), "%s: worst press to line below %d us, "
              "mean below %s (%.0f us, mean %.0f against %.0f us)" % (new[0], KEY_WORST_US, old[0], max(b),
                                                                    sum(b) / len(b), sum(a) / len(a)))


def storm_schedule(ms_insns, seed):
    """STORM_KEYS pressed and released at random, each edge with up to BOUNCE_MS of contact bounce, presses shorter
    than the lock among them, overlapping between keys."""
    rng = random.Random(seed)
    changes, presses = [], {}
    for bit in STORM_KEYS:
        t = 3.0 + rng.uniform(0, 2)
        presses[bit] = 0
        while t < STORM_MS:
            for value in (1, 0):
                bounce = rng.uniform(0, BOUNCE_MS) if rng.random() < 0.7 else 0.0
                toggles = sorted(rng.uniform(0, bounce) for _ in range(2 * rng.randrange(4) if bounce else 0))
                changes.append((t, bit, value))
                for n, dt in enumerate(toggles):
                    changes.append((t + dt, bit, value if n % 2 else 1 - value))
                presses[bit] += value
                t += rng.uniform(*EDGE_GAP_MS)
    changes.sort(key=lambda c: c[0])
    state, schedule = 0, [(0, 0, 0)]
    for t, bit, value in changes:
        state = state & ~(1 << bit) | value << bit
        schedule.append((t * ms_insns,) + key_pins(state))
    return schedule, presses


def key_transitions(line, bit):
    n, last = 0, 0
    for _, f in line.sent:
        if f[5] == 0x02:
            k = frame_keys(f) >> bit & 1
            n += k != last
            last = k
    return n


def test_key_storm(cpi, old, new):
    """Four keys bouncing and overlapping for STORM_MS, the host sending a version request every 5 ms at 1000000."""
    print("change 8: back-to-back key edges with contact bounce, host requests at 1000000")
    ms_insns = Line(cpi).ms_insns
    schedule, presses = storm_schedule(ms_insns, 21)
    host = [((5.0 + 5 * n) * ms_insns, frame(n + 1, 0x01, [0x02])) for n in range(int(STORM_MS / 5) - 1)]
    print("  %d pin changes, %d presses" % (len(schedule) - 1, sum(presses.values())))
    for label, image, mapf in (old, new):
        for still in (False, True):
            quiet = run_keys(image, mapf, cpi, still, [(0, 0, 0), (STORM_MS * ms_insns, 0, 0)])
            mcu = run_keys(image, mapf, cpi, still, schedule, host, tail_ms=2 * KEY_LOCK_US / 1000.0)
            line = mcu.line
            flips = {bit: key_transitions(line, bit) for bit in STORM_KEYS}
            replies = sum(1 for _, f in line.sent if f[5] == 0x01 and f[8] == 0x02)
            bad = stream_ok(line)
            print("  %s, sticks %s: %d frames (%d from SysTick), reported key changes %s for %s expected, %d version "
                  "replies, %d host bytes overwritten, main loop reports %.0f/s (%.0f/s without key changes), longest "
                  "SysTick %.1f us" % (label, "still" if still else "moving", len(line.sent),
                                       line.sent_from.count("SysTick_Handler"), [flips[b] for b in STORM_KEYS],
                                       [2 * presses[b] for b in STORM_KEYS], replies, line.overwritten,
                                       main_rate(mcu), main_rate(quiet), line.systick_longest / line.insns_per_cycle / 72))
            check(not bad and line.dma_busy_starts == 0 and line.dma_busy_writes == 0,
                  "%s: every frame whole, sequence numbers in order, key frames with the last sticks, no DMA start or "
                  "buffer write while a frame is fetched (%s)" % (label, bad[:3]))
            check(line.overwritten == 0 and replies == len(host), "%s: no host byte lost, %d of %d requests answered"
                  % (label, replies, len(host)))
            if label == new[0]:
                check(all(flips[b] == 2 * presses[b] for b in STORM_KEYS),
                      "%s: each press and each release reported exactly once despite the bounce" % label)
                busy = line.sent_from.count("SysTick_Handler") * FRAME_BYTES * line.char_insns(FAST_BAUD) / mcu.now
                check(main_rate(mcu) > main_rate(quiet) * (1 - busy - 0.01), "%s: the key frames take no more "
                      "from the main loop reports than their own line time (%.1f %%)" % (label, busy * 100))


def main():
    run_unit_tests("changes 1 and 2", [])
    run_unit_tests("change 3", ["-DMOD_RECOVERY=1", "-DMOD_TX_DMA=1", "-DMOD_LINK_SPEED=1"])
    images = [(name, MOD + "/out/thor-mod-%s.bin" % name, MOD + "/work/%s/thor.map" % name)
              for name in ("recovery", "recovery-txdma", "recovery-txdma-link", "recovery-txdma-link-stick",
                           "recovery-txdma-link-stick-keys")]
    for name, image, mapf in images:
        mcu = Mcu(image, mapf)
        test_reset_path(mcu, name)
        check(bauds(mcu) == [STOCK_BAUD], "%s: USART1 starts at 115200 (BAUD %s)" % (name, bauds(mcu)))
        sp = mcu.uc.reg_read(UC_ARM_REG_SP) - 64
        snap = mcu.snapshot()
        test_upgrade_request(mcu, snap, sp)
        test_poll(mcu, snap, sp)
        if "link" in name:
            test_link_speed(mcu, snap, sp, name)
    test_escalation(images[0][1], images[0][2])
    baseline = (MOD + "/work/baseline/thor.bin", MOD + "/work/baseline/thor.map")

    def fresh():
        return Mcu(*baseline), [(name, Mcu(image, mapf)) for name, image, mapf in images]

    base, mods = fresh()
    test_tx_dma(base, mods[1:-1])
    test_adc_trigger_and_debug_line([("baseline",) + baseline] + images)
    base, mods = fresh()
    test_stick_read_transactions(base, mods)
    base, mods = fresh()
    cpi = test_report_timing(base, [("step %d %s" % (step, name), mcu, path) for step, (name, mcu), path in
                                    zip((1, 2, 3, 4, 5), mods, ("polled", "dma", "link", "link", "link"))])
    base, mods = fresh()
    test_stick_read_real_time((("calibrated", cpi), ("Odin 3 calibration", ODIN3_CPI)), base, mods)
    for name, image, mapf in images[2:]:
        for run_cpi in (cpi, ODIN3_CPI):
            test_link_request_while_streaming("%s, %.2f cycles per instruction" % (name, run_cpi), image, mapf, run_cpi)
    base, mods = fresh()
    test_key_sampling(base, mods[-1][1])
    old, new = ("step 4",) + images[3][1:], ("step 5",) + images[4][1:]
    test_key_latency(cpi, old, new)
    test_key_storm(cpi, old, new)
    print("%d checks, %d failed" % (checks, len(failures)))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
