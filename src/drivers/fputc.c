/* printf output on the debug UART (USART0 of the GD32E23x, 0x40013800),
   in the form of fputc() of the GigaDevice GD32E23x examples. */
/* stdio.h of Arm Compiler holds pragmas, so FILE is declared here as stdio.h does */
typedef struct __FILE FILE;
#include "board.h"

int fputc(int ch, FILE *f)
{
    usart_data_transmit(USART0, (uint8_t)ch);
    while (RESET == usart_flag_get(USART0, USART_FLAG_TBE))
        ;
    return ch;
}
