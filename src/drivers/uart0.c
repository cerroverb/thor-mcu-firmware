/* Debug UART: USART0 of the GD32E23x (0x40013800) on PB6 TX and PB7 RX,
   115200 baud, receive interrupt. In the form of the GigaDevice GD32E23x
   USART examples (com_gpio_init and usart_config). */
#include "board.h"

void uart0_config(void)
{
    uart0_gpio_config();
    usart_deinit(USART0);
    usart_baudrate_set(USART0, 115200U);
    usart_flag_clear(USART0, USART_FLAG_ORERR);
    usart_interrupt_flag_clear(USART0, USART_INT_FLAG_RBNE);
    usart_overrun_disable(USART0);
    usart_transmit_config(USART0, USART_TRANSMIT_ENABLE);
    usart_receive_config(USART0, USART_RECEIVE_ENABLE);
    usart_interrupt_enable(USART0, USART_INT_RBNE);
    usart_enable(USART0);
}

void uart0_gpio_config(void)
{
    rcu_periph_clock_enable(RCU_GPIOB);
    rcu_periph_clock_enable(RCU_USART0);
    gpio_af_set(GPIOB, GPIO_AF_0, GPIO_PIN_6);
    gpio_af_set(GPIOB, GPIO_AF_0, GPIO_PIN_7);
    gpio_mode_set(GPIOB, GPIO_MODE_AF, GPIO_PUPD_PULLUP, GPIO_PIN_6);
    gpio_output_options_set(GPIOB, GPIO_OTYPE_PP, GPIO_OSPEED_50MHZ, GPIO_PIN_6);
    gpio_mode_set(GPIOB, GPIO_MODE_AF, GPIO_PUPD_PULLUP, GPIO_PIN_7);
    gpio_output_options_set(GPIOB, GPIO_OTYPE_PP, GPIO_OSPEED_50MHZ, GPIO_PIN_7);
}
