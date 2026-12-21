/* SPDX-License-Identifier: BSD-3-Clause */
/* isqrt and the quarter-wave table from AYNThorOS/thor-gamepad-mcu 8b3df3f src/stickmath.c; (c) 2026 The ThorOS Project, see ../recovery/LICENSE-ThorOS */
#ifndef STICK_MATH_H
#define STICK_MATH_H

#include <stdint.h>

#define STICK_SENSOR_BYTES 6

struct stick_cache {
    uint8_t sensor[STICK_SENSOR_BYTES];
    uint8_t valid;
    int16_t x;
    int16_t y;
};

uint32_t stick_radius_q30(uint32_t field_y, int32_t field_z_offset);
void stick_angle_q30(uint32_t angle_raw, int32_t *sin_q30, int32_t *cos_q30);
int stick_position_fast(const uint8_t *axis, int16_t *x, int16_t *y);
void stick_position_stock(const uint8_t *axis, int16_t *x, int16_t *y);
void stick_position(const uint8_t *axis, struct stick_cache *cache, int16_t *x, int16_t *y);

#endif
