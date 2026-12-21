/* Busy-wait delays. delay_ms assumes that mcu_time_ms wraps at 60000. */
#include <stdint.h>
#include "../include/odin3_mcu.h"

#define TICK_WRAP 60000U

volatile uint32_t delay_us_counter;     /* decremented by delay_us while nonzero, set nowhere */

void delay_ms(volatile uint32_t ms)
{
    volatile uint32_t start = mcu_time_ms;

    for (;;) {
        if (mcu_time_ms >= start) {
            if (mcu_time_ms - start >= ms)
                break;
        } else {
            if (mcu_time_ms - start + TICK_WRAP >= ms)
                break;
        }
    }
}

void delay_us(uint16_t count)
{
    volatile uint16_t i = 0;

    for (i = 0; i < count; i++) {
        if (delay_us_counter)
            delay_us_counter--;
    }
}
