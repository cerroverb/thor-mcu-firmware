/* SPDX-License-Identifier: BSD-3-Clause */
/* Ported from AYNThorOS/thor-gamepad-mcu 8b3df3f src/system.c and src/main.c (see recovery.h) */
#include "../include/mod_config.h"

#if MOD_RECOVERY

#include "recovery.h"
#include "boot_record.h"
#include "legacy_rx.h"
#include "../include/odin3_mcu.h"
#if MOD_LINK_SPEED
#include "../link/link_speed.h"
#endif

#define SRAM_BASE        0x20000000u
#define STACK_TOP        0x20001000u   /* initial SP of the stock Thor image, kept by mod/build.sh */
/* the ThorOS record address, above the 4 KB the Thor bootloader zero-fills (ThorOS DESIGN.md section 1) */
#define BOOT_RECORD_ADDR 0x20001000u

#define BL_INFO_PAGE     0x08002400u
#define FLASH_PAGE_SIZE  1024u

#define DEVSIG_DENSITY   (*(volatile const uint32_t *)0x1FFFF7E0u)  /* bits 31:16 SRAM in KB */
#define RCU_RSTSCK       (*(volatile uint32_t *)0x40021024u)
#define RCU_RSTSCK_RSTFC (1u << 24)

#define FWDGT_CTL        (*(volatile uint32_t *)0x40003000u)
#define FWDGT_PSC        (*(volatile uint32_t *)0x40003004u)
#define FWDGT_RLD        (*(volatile uint32_t *)0x40003008u)
#define FWDGT_STAT       (*(volatile uint32_t *)0x4000300Cu)
#define FWDGT_KEY_ENABLE 0xCCCCu
#define FWDGT_KEY_RELOAD 0xAAAAu
#define FWDGT_KEY_UNLOCK 0x5555u
#define FWDGT_STAT_PUD   (1u << 0)
#define FWDGT_STAT_RUD   (1u << 1)
/* 1 s nominal (ThorOS 250 ms): the stock init runs before the main loop feeds it */
#define FWDGT_PSC_DIV32  3u
#define FWDGT_RELOAD     1250u

#define FMC_KEY          (*(volatile uint32_t *)0x40022004u)
#define FMC_STAT         (*(volatile uint32_t *)0x4002200Cu)
#define FMC_CTL          (*(volatile uint32_t *)0x40022010u)
#define FMC_ADDR         (*(volatile uint32_t *)0x40022014u)
#define FMC_KEY1         0x45670123u
#define FMC_KEY2         0xCDEF89ABu
#define FMC_STAT_BUSY    (1u << 0)
#define FMC_STAT_PGERR   (1u << 2)
#define FMC_STAT_WPERR   (1u << 4)
#define FMC_STAT_ENDF    (1u << 5)
#define FMC_CTL_PER      (1u << 1)
#define FMC_CTL_START    (1u << 6)
#define FMC_CTL_LK       (1u << 7)

#define LINK_CMD          0x01u
#define SUBCMD_UPGRADE    0xE9u
/* unused by the stock firmware, so the reply also tells mod from stock */
#define SUBCMD_RECOVERY_STATUS 0xF0u

void nvic_system_reset(void);
void sendCmdData0Buf(unsigned char cmd, unsigned char data0, const unsigned char *buf, unsigned short length);

static struct legacy_rx recovery_rx;
static volatile uint8_t host_seen;
static volatile uint8_t rx_activity;
static volatile uint8_t status_requested;
static uint8_t link_marked;
static uint8_t healthy;
static uint32_t last_feed_ms;

static struct boot_record *boot_record_get(void)
{
    uint32_t sram_kb = DEVSIG_DENSITY >> 16;

    if (sram_kb > 64u || sram_kb * 1024u < BOOT_RECORD_ADDR - SRAM_BASE + sizeof(struct boot_record))
        return 0;
    return (struct boot_record *)BOOT_RECORD_ADDR;
}

static void watchdog_start(void)
{
    unsigned int loops = 1000000u;

    FWDGT_CTL = FWDGT_KEY_ENABLE;
    FWDGT_CTL = FWDGT_KEY_UNLOCK;
    FWDGT_PSC = FWDGT_PSC_DIV32;
    FWDGT_RLD = FWDGT_RELOAD;
    while (loops-- && (FWDGT_STAT & (FWDGT_STAT_PUD | FWDGT_STAT_RUD)))
        ;
    FWDGT_CTL = FWDGT_KEY_RELOAD;
}

void recovery_reset_entry(void)
{
    struct boot_record *record = boot_record_get();
    uint32_t rstsck = RCU_RSTSCK;

    RCU_RSTSCK = rstsck | RCU_RSTSCK_RSTFC;
    if (record && boot_record_on_reset(record, rstsck))
        enter_bootloader();
    watchdog_start();
}

static int info_page_erased(void)
{
    const volatile uint32_t *word = (const volatile uint32_t *)BL_INFO_PAGE;
    unsigned int i;

    for (i = 0; i < FLASH_PAGE_SIZE / 4u; i++)
        if (word[i] != 0xFFFFFFFFu)
            return 0;
    return 1;
}

void enter_bootloader(void)
{
    unsigned int tries;

    __builtin_arm_wsr("primask", 1);
    /* A key write while unlocked would lock the controller until reset. */
    if (FMC_CTL & FMC_CTL_LK) {
        FMC_KEY = FMC_KEY1;
        FMC_KEY = FMC_KEY2;
    }
    for (tries = 0; tries < 3u && !info_page_erased(); tries++) {
        FMC_STAT = FMC_STAT_ENDF | FMC_STAT_WPERR | FMC_STAT_PGERR;
        FMC_CTL |= FMC_CTL_PER;
        FMC_ADDR = BL_INFO_PAGE;
        FMC_CTL |= FMC_CTL_START;
        while (FMC_STAT & FMC_STAT_BUSY)
            ;
        FMC_CTL &= ~FMC_CTL_PER;
    }
    FMC_CTL |= FMC_CTL_LK;
    nvic_system_reset();
}

void recovery_rx_byte(uint8_t byte)
{
    rx_activity = 1;
    if (!legacy_rx_byte(&recovery_rx, byte))
        return;
    host_seen = 1;
#if MOD_LINK_SPEED
    link_speed_frame(&recovery_rx);
#endif
    if (recovery_rx.cmd != LINK_CMD || recovery_rx.len < 1u)
        return;
    if (recovery_rx.data0 == SUBCMD_UPGRADE)
        enter_bootloader();
    if (recovery_rx.data0 == SUBCMD_RECOVERY_STATUS)
        status_requested = 1;
}

static void put_le32(uint8_t *out, uint32_t value)
{
    out[0] = (uint8_t)value;
    out[1] = (uint8_t)(value >> 8);
    out[2] = (uint8_t)(value >> 16);
    out[3] = (uint8_t)(value >> 24);
}

static void recovery_send_status(const struct boot_record *record)
{
    uint8_t status[16] = { 0 };

    if (record) {
        status[0] = (uint8_t)record->boot_count;
        status[1] = (uint8_t)(record->boot_count >> 8);
        status[2] = (uint8_t)record->boot_failures;
        status[3] = 1;
        put_le32(&status[4], record->reset_flags);
        put_le32(&status[8], record->fault_pc);
        put_le32(&status[12], record->fault_lr);
    }
    sendCmdData0Buf(LINK_CMD, SUBCMD_RECOVERY_STATUS, status, sizeof(status));
}

void recovery_feed_watchdog(void)
{
    uint32_t now = mcu_time_ms;

    if (now != last_feed_ms) {
        last_feed_ms = now;
        FWDGT_CTL = FWDGT_KEY_RELOAD;
    }
}

void recovery_poll(void)
{
    struct boot_record *record = boot_record_get();
    uint32_t now = mcu_time_ms;

    if (host_seen && !link_marked) {
        if (record)
            boot_record_link_up(record);
        link_marked = 1;
    }
    if (!host_seen && rx_activity && now >= HOST_TIMEOUT_MS)
        enter_bootloader();
    if (status_requested) {
        status_requested = 0;
        recovery_send_status(record);
    }
    if (!healthy && now >= HEALTHY_UPTIME_MS) {
        if (record)
            boot_record_healthy(record);
        healthy = 1;
    }
    recovery_feed_watchdog();
}

void recovery_fault(const uint32_t *frame);
void recovery_fault(const uint32_t *frame)
{
    struct boot_record *record = boot_record_get();
    uint32_t sp = (uint32_t)frame;

    if (record) {
        if (sp >= SRAM_BASE && sp + 32u <= STACK_TOP && !(sp & 3u))
            boot_record_fault(record, frame[6], frame[5]);
        else
            boot_record_fault(record, 0xFFFFFFFFu, sp);
    }
    nvic_system_reset();
}

__attribute__((naked)) void HardFault_Handler(void)
{
    __asm volatile(
        "mrs r0, msp\n"
        "ldr r1, =recovery_fault\n"
        "bx r1\n"
        ".ltorg\n");
}

#endif
