#include "../drivers/gd32e23x.h"
#include "../include/mod_config.h"

/* USART1 (0x40004400) DMA channels: CH3 transmit, CH4 receive (GD32E23x library calls) */

#if MOD_TX_DMA
uint8_t usart1_dma_tx_buffer[USART1_DMA_TX_SIZE];  /* USART1 DMA transmit buffer, used by uart1_send_frame_dma */
#else
uint8_t usart1_dma_tx_buffer[32];  /* USART1 DMA transmit buffer */
#endif
uint8_t usart1_dma_rx_buffer[32];  /* USART1 DMA receive buffer */

void DMA_Config(void)
{
    dma_parameter_struct dma_init_struct = {0};
    dma_parameter_struct dma_rx_struct = {0};

    dma_deinit(DMA_CH3);
    dma_deinit(DMA_CH4);
    dma_struct_para_init(&dma_init_struct);
    dma_init_struct.direction = DMA_MEMORY_TO_PERIPHERAL;
    dma_init_struct.memory_addr = (uint32_t)usart1_dma_tx_buffer;
    dma_init_struct.memory_inc = DMA_MEMORY_INCREASE_ENABLE;
    dma_init_struct.memory_width = DMA_MEMORY_WIDTH_8BIT;
    dma_init_struct.number = sizeof(usart1_dma_tx_buffer);
    dma_init_struct.periph_addr = (uint32_t)&USART_TDATA(USART1);
    dma_init_struct.periph_inc = DMA_PERIPH_INCREASE_DISABLE;
    dma_init_struct.periph_width = DMA_PERIPHERAL_WIDTH_8BIT;
    dma_init_struct.priority = DMA_PRIORITY_ULTRA_HIGH;
    dma_init(DMA_CH3, &dma_init_struct);
    dma_circulation_disable(DMA_CH3);
    dma_memory_to_memory_disable(DMA_CH3);
    dma_channel_disable(DMA_CH3);
    usart_dma_transmit_config(USART1, USART_DENT_ENABLE);

    dma_rx_struct.direction = DMA_PERIPHERAL_TO_MEMORY;
    dma_rx_struct.memory_addr = (uint32_t)usart1_dma_rx_buffer;
    dma_rx_struct.memory_inc = DMA_MEMORY_INCREASE_ENABLE;
    dma_rx_struct.memory_width = DMA_MEMORY_WIDTH_8BIT;
    dma_rx_struct.number = sizeof(usart1_dma_rx_buffer);
    dma_rx_struct.periph_addr = USART_RDATA(USART1);
    dma_rx_struct.periph_inc = DMA_PERIPH_INCREASE_DISABLE;
    dma_rx_struct.periph_width = DMA_PERIPHERAL_WIDTH_8BIT;
    dma_rx_struct.priority = DMA_PRIORITY_LOW;
    dma_init(DMA_CH4, &dma_rx_struct);
    dma_circulation_enable(DMA_CH4);
    dma_memory_to_memory_disable(DMA_CH4);
    dma_channel_disable(DMA_CH4);
}
