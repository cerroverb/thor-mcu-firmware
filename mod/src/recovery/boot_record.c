/* SPDX-License-Identifier: BSD-3-Clause */
/* Ported from AYNThorOS/thor-gamepad-mcu 8b3df3f src/system.c (see boot_record.h) */
#include "boot_record.h"

/* Sealed so that stray writes or random power-on contents read as an empty record. */
static uint32_t boot_record_sum(const struct boot_record *r)
{
    return ~(r->magic ^ r->boot_failures ^ (r->fault_pending << 8) ^
             r->fault_pc ^ (r->fault_lr * 3u) ^ (r->boot_count << 16) ^
             (r->link_pending << 24) ^ (r->reset_flags >> 1));
}

static void boot_record_seal(struct boot_record *r)
{
    r->seal = boot_record_sum(r);
}

int boot_record_on_reset(struct boot_record *r, uint32_t rstsck)
{
    int failed = 0;

    if (r->magic != BOOT_RECORD_MAGIC || r->seal != boot_record_sum(r) ||
        (rstsck & RCU_RSTSCK_PORRSTF)) {
        r->magic = BOOT_RECORD_MAGIC;
        r->boot_failures = 0;
        r->fault_pending = 0;
        r->fault_pc = 0;
        r->fault_lr = 0;
        r->boot_count = 0;
        r->link_pending = 0;
    }
    r->reset_flags = rstsck;

    /* The last two do not rely on the reset flags, which the stock bootloader may clear. */
    if (r->fault_pending || (rstsck & (RCU_RSTSCK_FWDGTRSTF | RCU_RSTSCK_WWDGTRSTF)) ||
        r->link_pending)
        failed = 1;
    r->fault_pending = 0;
    r->link_pending = 1;
    if (failed && r->boot_failures < 255)
        r->boot_failures++;
    if (r->boot_count < 0xFFFF)
        r->boot_count++;

    if (r->boot_failures >= BOOTLOADER_AFTER) {
        r->boot_failures = 0;
        boot_record_seal(r);
        return 1;
    }
    boot_record_seal(r);
    return 0;
}

void boot_record_link_up(struct boot_record *r)
{
    r->link_pending = 0;
    boot_record_seal(r);
}

void boot_record_healthy(struct boot_record *r)
{
    r->boot_failures = 0;
    boot_record_seal(r);
}

void boot_record_fault(struct boot_record *r, uint32_t pc, uint32_t lr)
{
    r->fault_pc = pc;
    r->fault_lr = lr;
    r->fault_pending = 1;
    boot_record_seal(r);
}
