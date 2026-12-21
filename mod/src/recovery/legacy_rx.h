/* SPDX-License-Identifier: BSD-3-Clause */
/* Ported from legacy_decode(), AYNThorOS/thor-gamepad-mcu 8b3df3f src/proto.c; (c) 2026 The ThorOS Project, see LICENSE-ThorOS */
#ifndef LEGACY_RX_H
#define LEGACY_RX_H

#include <stdint.h>
#include "../include/mod_config.h"

/* McuProtocolMain drops frames with a length of RX_DATA_MAX (280) or more */
#define LEGACY_MAX_LEN 279u

struct legacy_rx {
    uint8_t state;
    uint8_t xor;
    uint8_t cmd;
    uint8_t data0;
    uint16_t len;
    uint16_t pos;
#if MOD_LINK_SPEED
    uint8_t data_head[4];
#endif
};

int legacy_rx_byte(struct legacy_rx *d, uint8_t b);

#endif
