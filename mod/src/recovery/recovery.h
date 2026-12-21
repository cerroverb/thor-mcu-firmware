/* SPDX-License-Identifier: BSD-3-Clause */
/* Ported from AYNThorOS/thor-gamepad-mcu 8b3df3f docs/DESIGN.md section 7, src/system.c, src/main.c; (c) 2026 The ThorOS Project, see LICENSE-ThorOS */
#ifndef RECOVERY_H
#define RECOVERY_H

#include <stdint.h>

/* bytes but no valid frame this long after start: the receive path is presumed broken */
#define HOST_TIMEOUT_MS 30000u
#define HEALTHY_UPTIME_MS 10000u

/* runs before SystemInit and __main, so it may use no RW or ZI data */
void recovery_reset_entry(void);
void recovery_rx_byte(uint8_t byte);
void recovery_poll(void);
void recovery_feed_watchdog(void);
void enter_bootloader(void);

#endif
