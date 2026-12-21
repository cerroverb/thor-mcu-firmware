/* Busy-wait delays. delay_ms assumes that mcu_time_ms wraps at 60000. */
#include <stdint.h>
#include "../include/odin3_mcu.h"
#include "../include/mod_config.h"
#if MOD_RECOVERY
#include "../recovery/recovery.h"
#endif

#define TICK_WRAP 60000U

volatile uint32_t delay_us_counter;     /* decremented by delay_us while nonzero, set nowhere */

void delay_ms(volatile uint32_t ms)
{
    volatile uint32_t start = mcu_time_ms;

    for (;;) {
#if MOD_RECOVERY
        /* the host's frame_rate sets this wait, so it has to feed the watchdog itself */
        recovery_feed_watchdog();
#endif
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
