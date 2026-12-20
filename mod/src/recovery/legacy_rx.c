/* SPDX-License-Identifier: BSD-3-Clause */
/* Ported from AYNThorOS/thor-gamepad-mcu 8b3df3f src/proto.c (see legacy_rx.h) */
#include "legacy_rx.h"

static const uint8_t legacy_magic[4] = { 0xA5, 0xD3, 0x5A, 0x3D };

enum { LS_MAGIC = 0, LS_SEQ = 4, LS_CMD, LS_LEN0, LS_LEN1, LS_DATA, LS_XOR };

int legacy_rx_byte(struct legacy_rx *d, uint8_t b)
{
    if (d->state < LS_SEQ) {
        if (b == legacy_magic[d->state])
            d->state++;
        else
            d->state = b == legacy_magic[0] ? 1 : 0;
        return 0;
    }

    switch (d->state) {
    case LS_SEQ:
        d->xor = b;
        d->state = LS_CMD;
        return 0;
    case LS_CMD:
        d->cmd = b;
        d->xor ^= b;
        d->state = LS_LEN0;
        return 0;
    case LS_LEN0:
        d->len = b;
        d->xor ^= b;
        d->state = LS_LEN1;
        return 0;
    case LS_LEN1:
        d->len |= (uint16_t)(b << 8);
        d->xor ^= b;
        if (d->len > LEGACY_MAX_LEN) {
            d->state = LS_MAGIC;
            return 0;
        }
        d->pos = 0;
        d->state = d->len ? LS_DATA : LS_XOR;
        return 0;
    case LS_DATA:
        if (d->pos == 0)
            d->data0 = b;
#if MOD_LINK_SPEED
        else if (d->pos <= sizeof(d->data_head))
            d->data_head[d->pos - 1] = b;
#endif
        d->pos++;
        d->xor ^= b;
        if (d->pos == d->len)
            d->state = LS_XOR;
        return 0;
    case LS_XOR:
    default:
        d->state = LS_MAGIC;
        return b == d->xor;
    }
}
