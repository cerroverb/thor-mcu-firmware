/* The two halves of the stock stick math of get_left_stick (../src/main/joystick_value.c), expressions copied as they are, for test/stick_verify.py */
#include <math.h>
#include <stdint.h>

void probe_stock_angle(uint16_t angle_raw, double *s, double *c)
{
    float angle = (float)angle_raw * 360.0f / 65535.0f / 180.0f * 3.1415925f;

    *s = sin(angle);
    *c = cos(angle);
}

float probe_stock_radius(int field_y, int field_z)
{
    float tilt = sin(atan((float)field_y / (float)(field_z - 32768) * 6.0f));
    double t = fabsf(tilt);
    float r;

    if (t < 0.3)
        r = t * 0.3;
    else if (t < 0.8)
        r = (t - 0.3) * 0.7 + 0.09;
    else
        r = t - 0.8 + 0.44;
    return r;
}
