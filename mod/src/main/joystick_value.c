#include <math.h>
#include "../include/odin3_mcu.h"
#include "../include/mod_config.h"
#if MOD_STICK_FAST
#include "../stick/stick_math.h"
#endif

#define STICK_SETTLE_READS 200
#define STICK_FIELD_CENTER 32768    /* z field word offset */
#define STICK_TILT_GAIN 6.0f
#define STICK_ANGLE_FULL_SCALE 65535.0f
#define STICK_PI 3.1415925f
#define STICK_RANGE 2400.0

#define APP_VERSION_WORD 0x08002404u   /* info page between bootloader and app, word +4 */

/* last reported values: a new reading replaces them only when it moved more than debounce */
uint32_t hold_adc_ch6;
uint32_t hold_adc_ch8;
int16_t hold_left_x;
int16_t hold_left_y;
int16_t hold_left_y_updates;    /* y updates since boot, stops at STICK_SETTLE_READS; below it every read is reported */
int16_t hold_right_x;
int16_t hold_right_y;
int16_t hold_right_y_updates;

uint32_t get_adc_value(uint8_t channel)
{
    uint32_t mean;
    uint32_t *last;

    switch (channel) {
    case ADC_CHANNEL_TRIGGER_LEFT:
        mean = data_adc6_mean;
        last = &hold_adc_ch6;
        break;
    case ADC_CHANNEL_TRIGGER_RIGHT:
        mean = data_adc8_mean;
        last = &hold_adc_ch8;
        break;
    default:
#line 203
        printf("E:%s(%d) unknown channel=[%x]", __func__, __LINE__, channel);
        printf("\r\n");
        mean = 0;
        break;
    }
    if ((int)(*last - mean) > debounce || (int)(*last - mean) < -debounce) {
        *last = mean;
        return mean;
    }
    return *last;
}

uint32_t get_app_version(void)
{
    return *(volatile uint32_t *)APP_VERSION_WORD;
}

#if MOD_STICK_FAST
static struct stick_cache stick_cache_left;
static struct stick_cache stick_cache_right;

/* the stock math of get_left_stick, the fallback of stick_position */
void stick_position_stock(const uint8_t *axis, int16_t *x, int16_t *y)
{
    uint16_t angle_raw = (axis[3] << 8) + axis[4];
    int field_y = (axis[5] << 8) + axis[6];
    int field_z = (axis[7] << 8) + axis[8];
    float tilt = sin(atan((float)field_y / (float)(field_z - STICK_FIELD_CENTER) * STICK_TILT_GAIN));
    double t = fabsf(tilt);
    float angle = (float)angle_raw * 360.0f / STICK_ANGLE_FULL_SCALE / 180.0f * STICK_PI;
    float r;

    if (t < 0.3)
        r = t * 0.3;
    else if (t < 0.8)
        r = (t - 0.3) * 0.7 + 0.09;
    else
        r = t - 0.8 + 0.44;
    *x = -r * sin(angle) * STICK_RANGE;
    *y = -r * cos(angle) * STICK_RANGE;
}
#endif

/* sensor bytes 3..8: angle word, then two field words (big endian) that give the tilt */
void get_left_stick(int16_t *x, int16_t *y)
{
#if MOD_STICK_FAST
    int16_t new_x;
    int16_t new_y;
    int16_t diff;

    stick_position(axis_data_left, &stick_cache_left, &new_x, &new_y);
#else
    uint16_t angle_raw = (axis_data_left[3] << 8) + axis_data_left[4];
    int field_y = (axis_data_left[5] << 8) + axis_data_left[6];
    int field_z = (axis_data_left[7] << 8) + axis_data_left[8];
    float tilt = sin(atan((float)field_y / (float)(field_z - STICK_FIELD_CENTER) * STICK_TILT_GAIN));
    double t = fabsf(tilt);
    float angle = (float)angle_raw * 360.0f / STICK_ANGLE_FULL_SCALE / 180.0f * STICK_PI;
    float r;
    int16_t new_x;
    int16_t new_y;
    int16_t diff;

    if (t < 0.3)
        r = t * 0.3;
    else if (t < 0.8)
        r = (t - 0.3) * 0.7 + 0.09;
    else
        r = t - 0.8 + 0.44;
    new_x = -r * sin(angle) * STICK_RANGE;
    new_y = -r * cos(angle) * STICK_RANGE;
#endif

    diff = hold_left_x - new_x;
    if (diff > debounce || diff < -debounce || hold_left_y_updates < STICK_SETTLE_READS) {
        hold_left_x = new_x;
        *x = new_x;
    }
    diff = hold_left_y - new_y;
    if (diff > debounce || diff < -debounce || hold_left_y_updates < STICK_SETTLE_READS) {
        int16_t reads = hold_left_y_updates;

        hold_left_y = new_y;
        *y = new_y;
        if (reads < STICK_SETTLE_READS)
            hold_left_y_updates = reads + 1;
    }
}

void get_right_stick(int16_t *x, int16_t *y)
{
#if MOD_STICK_FAST
    int16_t new_x;
    int16_t new_y;
    int16_t diff;

    stick_position(axis_data_right, &stick_cache_right, &new_x, &new_y);
#else
    uint16_t angle_raw = (axis_data_right[3] << 8) + axis_data_right[4];
    int field_y = (axis_data_right[5] << 8) + axis_data_right[6];
    int field_z = (axis_data_right[7] << 8) + axis_data_right[8];
    float tilt = sin(atan((float)field_y / (float)(field_z - STICK_FIELD_CENTER) * STICK_TILT_GAIN));
    double t = fabsf(tilt);
    float angle = (float)angle_raw * 360.0f / STICK_ANGLE_FULL_SCALE / 180.0f * STICK_PI;
    float r;
    int16_t new_x;
    int16_t new_y;
    int16_t diff;

    if (t < 0.3)
        r = t * 0.3;
    else if (t < 0.8)
        r = (t - 0.3) * 0.7 + 0.09;
    else
        r = t - 0.8 + 0.44;
    new_x = -r * sin(angle) * STICK_RANGE;
    new_y = -r * cos(angle) * STICK_RANGE;
#endif

    diff = hold_right_x - new_x;
    if (diff > debounce || diff < -debounce || hold_right_y_updates < STICK_SETTLE_READS) {
        hold_right_x = new_x;
        *x = new_x;
    }
    diff = hold_right_y - new_y;
    if (diff > debounce || diff < -debounce || hold_right_y_updates < STICK_SETTLE_READS) {
        int16_t reads = hold_right_y_updates;

        hold_right_y = new_y;
        *y = new_y;
        if (reads < STICK_SETTLE_READS)
            hold_right_y_updates = reads + 1;
    }
}

