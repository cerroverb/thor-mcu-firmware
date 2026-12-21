/* ADC setup for the two stick channels (PA6 = channel 6, PB0 = channel 8),
   scan mode, software trigger, 16x oversampling with 4-bit shift, results by
   DMA (dma_config) and an end of conversion interrupt. In the form of
   adc_config() of the GigaDevice GD32E23x ADC examples. */
#include "board.h"

void adc_config(void)
{
    adc_special_function_config(ADC_SCAN_MODE, ENABLE);
    adc_external_trigger_source_config(ADC_REGULAR_CHANNEL, ADC_EXTTRIG_REGULAR_NONE);
    adc_data_alignment_config(ADC_DATAALIGN_RIGHT);
    adc_channel_length_config(ADC_REGULAR_CHANNEL, 2U);
    adc_regular_channel_config(0U, ADC_CHANNEL_6, ADC_SAMPLETIME_7POINT5);
    adc_regular_channel_config(1U, ADC_CHANNEL_8, ADC_SAMPLETIME_7POINT5);
    adc_external_trigger_config(ADC_REGULAR_CHANNEL, ENABLE);
    adc_oversample_mode_config(ADC_OVERSAMPLING_ALL_CONVERT, ADC_OVERSAMPLING_SHIFT_4B, ADC_OVERSAMPLING_RATIO_MUL16);
    adc_oversample_mode_enable();
    adc_enable();
    delay_ms(20U);
    adc_calibration_enable();
    adc_dma_mode_enable();
    adc_interrupt_enable(ADC_INT_EOC);
    nvic_irq_enable(ADC_CMP_IRQn, 0U);
    adc_software_trigger_enable(ADC_REGULAR_CHANNEL);
}
