/* SPDX-License-Identifier: BSD-3-Clause */
/* Keys sampled in SysTick, a changed key sent at once in a report frame with the last stick values (key_fast.h) */
#include "../include/mod_config.h"

#if MOD_KEY_FAST

#include <string.h>
#include "key_fast.h"
#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"

#define TICKS_PER_KEY_SAMPLE 2      /* 5 kHz at the 10 kHz SysTick */
#define KEY_LOCK_SAMPLES 25         /* 5 ms, the ThorOS key_debounce_us default */
#define KEY_PINS_A 0xFF80u          /* PA7 to PA15 */
#define KEY_PINS_B 0x01BEu          /* PB1 to PB5, PB7, PB8 */
#define PORT_B 16                   /* port B pins are bits 16 to 31 of a pin word */

/* pin word bit of each report key bit, in the order of read_key */
static const uint8_t key_pin[16] = {
    9, 10, PORT_B + 2, 8, 15, PORT_B + 3, 11, 12,
    7, PORT_B + 1, PORT_B + 5, PORT_B + 8, 13, 14, PORT_B + 4, PORT_B + 7
};

static uint32_t pins_stable;
static uint32_t pins_locked;
static uint8_t lock_samples[32];
static uint8_t ticks_to_sample;
static volatile uint16_t keys_debounced;
static uint16_t keys_sent;
static volatile uint8_t key_frame_open;
static uint8_t report_frame[FRAME_DATA + REPORT_LENGTH + 1] = {
    FRAME_HEAD_1, FRAME_HEAD_2, FRAME_HEAD_3, FRAME_HEAD_4, 0, FRAME_CMD_STATUS, REPORT_LENGTH, 0
};

static uint32_t pins_pressed(void)
{
    return (~GPIO_ISTAT(GPIOA) & KEY_PINS_A) | (~GPIO_ISTAT(GPIOB) & KEY_PINS_B) << PORT_B;
}

static uint16_t keys_of_pins(uint32_t pins)
{
    uint16_t keys = 0;
    unsigned int i;

    for (i = 0; i < 16; i++)
        if (pins >> key_pin[i] & 1)
            keys |= 1u << i;
    return keys;
}

/* a pin change is taken on its first sample, then that pin is ignored for KEY_LOCK_SAMPLES samples */
static void key_sample(void)
{
    uint32_t changed = (pins_pressed() ^ pins_stable) & ~pins_locked;
    uint32_t locked = pins_locked;
    unsigned int i;

    for (i = 0; locked; i++, locked >>= 1)
        if ((locked & 1) && --lock_samples[i] == 0)
            pins_locked &= ~(1u << i);
    if (!changed)
        return;
    pins_stable ^= changed;
    pins_locked |= changed;
    for (i = 0; changed; i++, changed >>= 1)
        if (changed & 1)
            lock_samples[i] = KEY_LOCK_SAMPLES;
    keys_debounced = keys_of_pins(pins_stable);
}

static void report_frame_send(void)
{
    uint16_t keys = keys_debounced;

    report_frame[FRAME_DATA] = (uint8_t)keys;
    report_frame[FRAME_DATA + 1] = (uint8_t)(keys >> 8);
    keys_sent = keys;
    write_frame(report_frame, FRAME_DATA + REPORT_LENGTH);
}

/* SysTick: the main loop touches no frame, sequence number or DMA buffer while the window is open */
void key_tick(void)
{
    if (++ticks_to_sample == TICKS_PER_KEY_SAMPLE) {
        ticks_to_sample = 0;
        key_sample();
    }
    if (key_frame_open && keys_debounced != keys_sent && uart1_tx_idle())
        report_frame_send();
}

void key_frame_window_open(void)
{
    key_frame_open = 1;
}

/* the report of the main loop: the new stick values and the keys of the last sample */
void key_report_send(void)
{
    key_frame_open = 0;
    /* SysTick may write report_frame up to the store above, so no frame write may move before it */
    __asm volatile("" ::: "memory");
    memcpy(&report_frame[FRAME_DATA], &joystick_report, REPORT_LENGTH);
    report_frame_send();
}

#endif
