/* SPDX-License-Identifier: BSD-3-Clause */
/* Ported from AYNThorOS/thor-gamepad-mcu 8b3df3f src/cmd.c baud_poll(), src/link.c link_set_baud(), docs/PROTOCOL.md SET_BAUD; (c) 2026 The ThorOS Project, see ../recovery/LICENSE-ThorOS */
#ifndef LINK_SPEED_H
#define LINK_SPEED_H

#include <stdint.h>
#include "../recovery/legacy_rx.h"

/* unused by the stock firmware (processData logs it as unknown) */
#define COMMOD_LINK_SPEED 0xF1u
#define LINK_SPEED_OK 0u
#define LINK_SPEED_REFUSED 1u

#define LINK_RATE_DEFAULT 115200u
/* TGP_BAUD_COMMIT_MS of ThorOS */
#define LINK_COMMIT_MS 200u
/* FAST_LINK_MAX_ERRORS of ThorOS */
#define LINK_MAX_ERRORS 4u

void link_speed_line_check(void);
void link_speed_frame(const struct legacy_rx *frame);
void link_speed_poll(void);
int link_speed_switching(void);

#endif
