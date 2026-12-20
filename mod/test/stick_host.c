/* Host side of test/stick_verify.py, built with ../src/stick/stick_math.c and ThorOS stickmath.c (8b3df3f) */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "stick_math.h"
#include "stickmath.h"

#define FIELD_CENTER 32768
#define STOCK_PI ((double)3.1415925f)

void stick_position_stock(const uint8_t *axis, int16_t *x, int16_t *y)
{
    (void)axis; (void)x; (void)y;
    fprintf(stderr, "stick_position_stock runs only in the emulator\n");
    abort();
}

/* the stock curve on the exact tilt 6 fy / sqrt(d^2 + 36 fy^2), in long double */
long double ref_radius(uint32_t field_y, int32_t offset)
{
    long double num = 6.0L * field_y;
    long double t = num / sqrtl((long double)offset * offset + num * num);

    if (t < 0.3L)
        return t * 0.3L;
    if (t < 0.8L)
        return (t - 0.3L) * 0.7L + 0.09L;
    return t - 0.8L + 0.44L;
}

void ref_angle(uint32_t angle_raw, long double *s, long double *c)
{
    long double angle = angle_raw * 2.0L * (long double)STOCK_PI / 65535.0L;

    *s = sinl(angle);
    *c = cosl(angle);
}

/* max |stick_radius_q30 - exact| over field_y in [fy_lo, fy_hi) and every offset != 0, in units of 2^-30 */
double radius_scan(uint32_t fy_lo, uint32_t fy_hi)
{
    double max_err = 0;

#pragma omp parallel for schedule(dynamic, 64) reduction(max:max_err)
    for (uint32_t fy = fy_lo; fy < fy_hi; fy++) {
        double num = 6.0 * fy;
        for (int32_t d = -32768; d < 32768; d++) {
            double t, r, err;

            if (!d)
                continue;
            t = num / sqrt((double)d * d + num * num);
            r = t < 0.3 ? t * 0.3 : t < 0.8 ? (t - 0.3) * 0.7 + 0.09 : t - 0.8 + 0.44;
            err = fabs(stick_radius_q30(fy, d) - ldexp(r, 30));
            if (err > max_err)
                max_err = err;
        }
    }
    return max_err;
}

/* plain candidate: ThorOS stick_from_sensor tilt (stickmath.c 8b3df3f), gain 6, sin_q15/cos_q15, stock curve, truncation */
static int16_t candidate_axis(int32_t radius_q15, int32_t factor_q15)
{
    int64_t v = -(int64_t)radius_q15 * factor_q15 * 2400;

    return (int16_t)(v / ((int64_t)1 << 30));
}

void candidate_position(uint32_t angle_raw, uint32_t field_y, uint32_t field_z, int16_t *x, int16_t *y)
{
    uint32_t num = (field_y * 1536u) >> 8;
    int32_t zc = (int32_t)field_z - FIELD_CENTER;
    uint32_t den = (uint32_t)(zc < 0 ? -zc : zc);
    uint32_t s, t;
    int32_t r;

    while (num >= 32768 || den >= 32768) {
        num >>= 1;
        den >>= 1;
    }
    s = isqrt32(num * num + den * den);
    if (!s) {
        *x = 0;
        *y = 0;
        return;
    }
    t = (num << 15) / s;
    if (t > Q15_ONE)
        t = Q15_ONE;
    if (t < 9830)
        r = t * 3 / 10;
    else if (t < 26214)
        r = t * 7 / 10 - 3932;
    else
        r = t - 11796;
    *x = candidate_axis(r, sin_q15((uint16_t)angle_raw));
    *y = candidate_axis(r, cos_q15((uint16_t)angle_raw));
}
