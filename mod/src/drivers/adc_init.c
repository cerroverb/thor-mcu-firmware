/* Stick ADC bring-up: clocks, analog pins PA6 and PB0, DMA, ADC, the TIMER2
   time base, then a wait for time flag 8 from Timer_GetFlag. */
#include "board.h"

void adc_init(void)
{
    rcu_config();
    gpio_mode_set(GPIOA, GPIO_MODE_ANALOG, GPIO_PUPD_NONE, GPIO_PIN_6);
    gpio_mode_set(GPIOB, GPIO_MODE_ANALOG, GPIO_PUPD_NONE, GPIO_PIN_0);
    dma_config();
    adc_config();
    timer_config();
    while (!Timer_GetFlag(8))
        ;
}
