#include "../drivers/gd32e23x.h"

#include "../include/odin3_mcu.h"

void TIMER2_IRQHandler(void)
{
    if (timer_interrupt_flag_get(TIMER2, TIMER_INT_FLAG_UP) == SET) {
        timer_flag_clear(TIMER2, TIMER_INT_FLAG_UP);
        adc_software_trigger_enable(ADC_REGULAR_CHANNEL);
        timer2_update_count++;
    }
}
