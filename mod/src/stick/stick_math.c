/* SPDX-License-Identifier: BSD-3-Clause */
/* Stock stick math (get_left_stick, ../main/joystick_value.c) in fixed point, a result is used only when its error bound proves the stock int16 */
#include "../include/mod_config.h"

#if MOD_STICK_FAST

#include <string.h>
#include "stick_math.h"

#define Q30_ONE (1 << 30)
#define FIELD_CENTER 32768
#define TILT_GAIN 6u
#define STICK_RANGE 2400
#define SENSOR_FIRST 3                  /* angle word, field y word, field z word */

/* 2^32 / 65535 = 65537 + 1 / 65535, so 2^32 * 3.1415925f / (pi * 65535) = 65537 - 52591.13 / 2^24 */
#define TURN_SHORTFALL_Q24 52591u
#define HALF_PI_Q30 1686629713
#define TABLE_STEPS 32

/* stock response curve: 0.3 t below 0.3, 0.7 t - 0.12 below 0.8, t - 0.36 above */
#define CURVE_LOW_Q30 322122547u
#define CURVE_HIGH_Q30 858993459u
#define CURVE_MID_OFFSET_Q30 128849019u
#define CURVE_HIGH_OFFSET_Q30 386547057u

/* error bounds in Q30 counts, derived in mod/README.md (change 7) and checked by test/stick_verify.py */
#define BOUND_RADIUS_Q30 290000
#define BOUND_ANGLE_Q30 1700000

/* round(2^30 sin((i + 0.5) pi / 64)): ThorOS quarter-wave table at Q30, sampled between points */
static const int32_t sin_table[TABLE_STEPS] = {
    26350943, 78989349, 131437462, 183568930, 235258165, 286380643, 336813204, 386434353,
    435124548, 482766489, 529245404, 574449320, 618269338, 660599890, 701339000, 740388522,
    777654384, 813046808, 846480531, 877875009, 907154608, 934248793, 959092290, 981625251,
    1001793390, 1019548121, 1034846671, 1047652185, 1057933813, 1065666786, 1070832474, 1073418433,
};

/* 32 x 32 to 64 bit from 16-bit halves, because the stock image has no __aeabi_lmul to share */
static uint64_t mul_u32_wide(uint32_t a, uint32_t b)
{
    uint32_t a_low = a & 0xFFFF, a_high = a >> 16, b_low = b & 0xFFFF, b_high = b >> 16;

    return ((uint64_t)(a_high * b_high) << 32) + ((uint64_t)(a_high * b_low) << 16) +
           ((uint64_t)(a_low * b_high) << 16) + a_low * b_low;
}

static int64_t mul_s32_wide(int32_t a, int32_t b)
{
    uint64_t product = mul_u32_wide(a < 0 ? -(uint32_t)a : (uint32_t)a, b < 0 ? -(uint32_t)b : (uint32_t)b);

    return (a < 0) != (b < 0) ? -(int64_t)product : (int64_t)product;
}

static int32_t mul_q30(int32_t a, int32_t b)
{
    return (int32_t)(mul_s32_wide(a, b) >> 30);
}

/* isqrt32 of ThorOS widened to 64 bits */
static uint32_t isqrt64(uint64_t v)
{
    uint64_t res = 0;
    uint64_t bit = (uint64_t)1 << 62;

    while (bit > v)
        bit >>= 2;
    while (bit) {
        if (v >= res + bit) {
            v -= res + bit;
            res = (res >> 1) + bit;
        } else {
            res >>= 1;
        }
        bit >>= 2;
    }
    return (uint32_t)res;
}

/* curve(sin(atan(6 field_y / offset))) = curve(6 field_y / sqrt(offset^2 + 36 field_y^2)), offset != 0 */
uint32_t stick_radius_q30(uint32_t field_y, int32_t field_z_offset)
{
    uint32_t num = TILT_GAIN * field_y;
    uint64_t den = (uint64_t)(uint32_t)(field_z_offset * field_z_offset) + mul_u32_wide(num, num);
    uint32_t shift = 0;
    uint32_t root;
    uint32_t rem;
    uint32_t tilt = 0;
    int bit;

    /* den scaled by 4^shift into [2^60, 2^62) gives a 31-bit root */
    while (den < ((uint64_t)1 << 60)) {
        den <<= 2;
        shift++;
    }
    root = isqrt64(den);
    rem = num << shift;
    for (bit = 30; bit >= 0; bit--) {
        tilt <<= 1;
        if (rem >= root) {
            rem -= root;
            tilt |= 1;
        }
        rem <<= 1;
    }
    if (tilt < CURVE_LOW_Q30)
        return tilt * 3 / 10;
    if (tilt < CURVE_HIGH_Q30)
        return tilt - tilt * 3 / 10 - CURVE_MID_OFFSET_Q30;
    return tilt - CURVE_HIGH_OFFSET_Q30;
}

/* sin and cos of angle_raw * 360 / 65535 / 180 * 3.1415925f: table point plus Taylor terms to the fourth order */
void stick_angle_q30(uint32_t angle_raw, int32_t *sin_q30, int32_t *cos_q30)
{
    uint32_t turn = angle_raw * 65537u - ((angle_raw * TURN_SHORTFALL_Q24) >> 24);
    uint32_t index = (turn >> 25) & (TABLE_STEPS - 1);
    int32_t step = (int32_t)(turn & 0x1FFFFFF) - 0x1000000;
    int32_t delta = mul_q30(step, HALF_PI_Q30);
    uint32_t delta2 = (uint32_t)mul_q30(delta, delta);
    int32_t cos_delta = Q30_ONE - (int32_t)(delta2 / 2) + (int32_t)((uint32_t)mul_q30(delta2, delta2) / 24);
    int32_t sin_delta = delta - mul_q30(delta, delta2 / 6);
    int32_t s0 = sin_table[index];
    int32_t c0 = sin_table[TABLE_STEPS - 1 - index];
    int32_t sin_x = mul_q30(s0, cos_delta) + mul_q30(c0, sin_delta);
    int32_t cos_x = mul_q30(c0, cos_delta) - mul_q30(s0, sin_delta);

    switch (turn >> 30) {
    case 0:
        *sin_q30 = sin_x;
        *cos_q30 = cos_x;
        break;
    case 1:
        *sin_q30 = cos_x;
        *cos_q30 = -sin_x;
        break;
    case 2:
        *sin_q30 = -sin_x;
        *cos_q30 = -cos_x;
        break;
    default:
        *sin_q30 = -cos_x;
        *cos_q30 = sin_x;
        break;
    }
}

static int32_t trunc_q30(int64_t v)
{
    return v >= 0 ? (int32_t)(v >> 30) : -(int32_t)(-v >> 30);
}

/* -radius * factor * 2400 truncated, when every value within bound truncates alike */
static int stick_axis(int32_t radius, int32_t factor, int32_t bound, int16_t *out)
{
    int64_t value = -mul_s32_wide(mul_q30(radius, factor), STICK_RANGE);
    int32_t low = trunc_q30(value - bound);

    if (low != trunc_q30(value + bound))
        return 0;
    *out = (int16_t)low;
    return 1;
}

int stick_position_fast(const uint8_t *axis, int16_t *x, int16_t *y)
{
    const uint8_t *sensor = axis + SENSOR_FIRST;
    uint32_t angle_raw = (sensor[0] << 8) + sensor[1];
    uint32_t field_y = (sensor[2] << 8) + sensor[3];
    int32_t offset = (sensor[4] << 8) + sensor[5] - FIELD_CENTER;
    int32_t radius;
    int32_t sin_q30;
    int32_t cos_q30;
    int32_t bound;

    /* the stock division by zero gives inf or nan */
    if (offset == 0)
        return 0;
    radius = (int32_t)stick_radius_q30(field_y, offset);
    stick_angle_q30(angle_raw, &sin_q30, &cos_q30);
    bound = BOUND_RADIUS_Q30 + mul_q30(radius, BOUND_ANGLE_Q30);
    return stick_axis(radius, sin_q30, bound, x) && stick_axis(radius, cos_q30, bound, y);
}

/* a byte loop, because memcmp is not in the stock image */
static int sensor_changed(const struct stick_cache *cache, const uint8_t *sensor)
{
    unsigned int i;

    for (i = 0; i < STICK_SENSOR_BYTES; i++)
        if (cache->sensor[i] != sensor[i])
            return 1;
    return 0;
}

/* the stick math runs only when the sensor bytes changed since the last report */
void stick_position(const uint8_t *axis, struct stick_cache *cache, int16_t *x, int16_t *y)
{
    if (!cache->valid || sensor_changed(cache, axis + SENSOR_FIRST)) {
        if (!stick_position_fast(axis, &cache->x, &cache->y))
            stick_position_stock(axis, &cache->x, &cache->y);
        memcpy(cache->sensor, axis + SENSOR_FIRST, STICK_SENSOR_BYTES);
        cache->valid = 1;
    }
    *x = cache->x;
    *y = cache->y;
}

#endif
