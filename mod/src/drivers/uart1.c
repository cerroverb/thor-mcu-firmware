/* Android link UART: USART1 of the GD32E23x (0x40004400) on PA2 TX and PA3 RX,
   115200 baud 8N1, receive interrupt, DMA channel 3/4 interrupt enabled. */
#include <string.h>
#include "board.h"

void uart1_config(void)
{
    USART2_gpio_config();
    nvic_irq_enable(USART1_IRQn, 0U);
    rcu_periph_clock_enable(RCU_USART1);
    usart_deinit(USART1);
    usart_baudrate_set(USART1, 115200U);
    usart_parity_config(USART1, USART_PM_NONE);
    usart_word_length_set(USART1, USART_WL_8BIT);
    usart_stop_bit_set(USART1, USART_STB_1BIT);
    usart_interrupt_flag_clear(USART1, USART_INT_FLAG_RBNE);
    usart_interrupt_flag_clear(USART1, USART_INT_FLAG_TBE);
    usart_overrun_disable(USART1);
    usart_transmit_config(USART1, USART_TRANSMIT_ENABLE);
    usart_receive_config(USART1, USART_RECEIVE_ENABLE);
    usart_interrupt_enable(USART1, USART_INT_RBNE);
    usart_enable(USART1);
    nvic_irq_enable(DMA_Channel3_4_IRQn, 0U);
    DMA_Config();
}

#if MOD_TX_DMA
/* DMA restart order from tx_kick(), AYNThorOS/thor-gamepad-mcu 8b3df3f src/link.c, (c) 2026 The ThorOS Project, BSD-3-Clause */
extern uint8_t usart1_dma_tx_buffer[USART1_DMA_TX_SIZE];

static unsigned int uart1_dma_bytes_left(void)
{
    if (!(DMA_CH3CTL & DMA_CHXCTL_CHEN))
        return 0;
    return DMA_CH3CNT;
}

void uart1_tx_wait(unsigned int bytes_left)
{
    while (uart1_dma_bytes_left() > bytes_left)
        ;
}

void uart1_send_frame_dma(const uint8_t *frame, uint16_t length)
{
    uart1_tx_wait(0);
    memcpy(usart1_dma_tx_buffer, frame, length);
    DMA_CH3CTL &= ~DMA_CHXCTL_CHEN;
    DMA_INTC = DMA_FLAG_ADD(DMA_INTC_GIFC, DMA_CH3);
    DMA_CH3MADDR = (uint32_t)usart1_dma_tx_buffer;
    DMA_CH3CNT = length;
    DMA_CH3CTL |= DMA_CHXCTL_CHEN;
}
#endif

#if MOD_KEY_FAST
int uart1_tx_idle(void)
{
    return uart1_dma_bytes_left() == 0;
}
#endif

void uart1_send_byte(uint8_t ch)
{
#if MOD_TX_DMA
    uart1_tx_wait(0);
#endif
    while (RESET == usart_flag_get(USART1, USART_FLAG_TBE))
        ;
    usart_data_transmit(USART1, ch);
}
