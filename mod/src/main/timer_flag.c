#include "../include/odin3_mcu.h"

uint16_t cnt_ms;         /* ms steps consumed, wraps at 1000 */
uint8_t cnt_time_flags;      /* pending TIME_FLAG_* bits */

/* tests and clears the requested bits; a separate return path keeps the flag load out of the entry block as in the firmware */
static int time_flag_take(uint8_t mask)
{
    if (cnt_time_flags & mask) {
        cnt_time_flags &= ~mask;
        return 1;
    }
    return 0;
}

int Timer_GetFlag(uint8_t mask)
{
    if (tick_ms_pending == 0)
        return time_flag_take(mask);
    tick_ms_pending--;
    cnt_ms++;
    cnt_time_flags |= TIME_FLAG_1;
    if (cnt_ms % 5 == 0)
        cnt_time_flags |= TIME_FLAG_5;
    if (cnt_ms % 10 == 0)
        cnt_time_flags |= TIME_FLAG_10;
    if (cnt_ms % 25 == 0)
        cnt_time_flags |= TIME_FLAG_25;
    if (cnt_ms % 50 == 0)
        cnt_time_flags |= TIME_FLAG_50;
    if (cnt_ms % 100 == 0)
        cnt_time_flags |= TIME_FLAG_100;
    if (cnt_ms % 500 == 0)
        cnt_time_flags |= TIME_FLAG_500;
    if (cnt_ms % 1000 == 0) {
        cnt_ms = 0;
        cnt_time_flags |= TIME_FLAG_1000;
    }
    return time_flag_take(mask);
}
