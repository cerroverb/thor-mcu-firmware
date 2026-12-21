/* Android link UART: USART1 of the GD32E23x (0x40004400) on PA2 TX and PA3 RX,
   115200 baud 8N1, receive interrupt, DMA channel 3/4 interrupt enabled. */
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

void uart1_send_byte(uint8_t ch)
{
    while (RESET == usart_flag_get(USART1, USART_FLAG_TBE))
        ;
    usart_data_transmit(USART1, ch);
}
