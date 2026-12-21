/* DMA channel 0 moves the two ADC regular channel results into data_adc_dma_buffer,
   in the form of dma_config() of the GigaDevice GD32E23x ADC DMA example. */
#include "board.h"

uint16_t data_adc_dma_buffer[2];

void dma_config(void)
{
    dma_parameter_struct dma_data_parameter;

    rcu_periph_clock_enable(RCU_DMA);
    rcu_periph_clock_enable(RCU_ADC);
    dma_deinit(DMA_CH0);
    dma_data_parameter.periph_addr  = (uint32_t)(&ADC_RDATA);
    dma_data_parameter.periph_inc   = DMA_PERIPH_INCREASE_DISABLE;
    dma_data_parameter.memory_addr  = (uint32_t)(&data_adc_dma_buffer);
    dma_data_parameter.memory_inc   = DMA_MEMORY_INCREASE_ENABLE;
    dma_data_parameter.periph_width = DMA_PERIPHERAL_WIDTH_16BIT;
    dma_data_parameter.memory_width = DMA_MEMORY_WIDTH_16BIT;
    dma_data_parameter.direction    = DMA_PERIPHERAL_TO_MEMORY;
    dma_data_parameter.number       = 2U;
    dma_data_parameter.priority     = DMA_PRIORITY_HIGH;
    dma_init(DMA_CH0, &dma_data_parameter);
    dma_circulation_enable(DMA_CH0);
    dma_memory_to_memory_disable(DMA_CH0);
    dma_channel_enable(DMA_CH0);
}
