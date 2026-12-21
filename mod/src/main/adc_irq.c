#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"

#define COUNT_PERIOD_MS 1000

uint32_t data_adc6_mean;
uint32_t data_adc8_mean;
uint32_t adc_eoc_count;          /* ADC end of conversion interrupts in the current second */
uint32_t adc_count_start;        /* mcu_time_ms when the counts restarted */
uint32_t timer2_update_count;

void ADC_CMP_IRQHandler(void)
{
    adc_interrupt_flag_clear(ADC_INT_FLAG_EOC);
    data_adc6_mean = data_filter_adc0(data_adc_dma_buffer[0]);
    data_adc8_mean = data_filter_adc1(data_adc_dma_buffer[1]);
    adc_eoc_count++;
    if (mcu_time_ms - adc_count_start > COUNT_PERIOD_MS) {
        timer2_update_count = 0;
        adc_eoc_count = 0;
        adc_count_start = mcu_time_ms;
    }
}
