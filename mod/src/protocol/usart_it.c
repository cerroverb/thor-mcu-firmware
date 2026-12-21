#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"
#include "../include/mod_config.h"
#if MOD_RECOVERY
#include "../recovery/recovery.h"
#endif
#if MOD_LINK_SPEED
#include "../link/link_speed.h"
#endif

#define ASCII_MASK 0x7f

unsigned char rx_debug_byte;    /* last byte received on the debug UART, echoed back */

void USART0_IRQHandler(void)
{
    if (usart_flag_get(USART0, USART_FLAG_RBNE))
        rx_debug_byte = usart_data_receive(USART0) & ASCII_MASK;
    if (usart_flag_get(USART0, USART_FLAG_TBE)) {
        usart_data_transmit(USART0, rx_debug_byte);
        while (!usart_flag_get(USART0, USART_FLAG_TBE))
            ;
    }
}

void USART1_IRQHandler(void)
{
    if (usart_flag_get(USART1, USART_FLAG_RBNE)) {
        unsigned char byte;

#if MOD_LINK_SPEED
        link_speed_line_check();
#endif
        byte = usart_data_receive(USART1);

#if MOD_RECOVERY
        recovery_rx_byte(byte);
#endif
        McuProtocolMain(byte);
    }
}
