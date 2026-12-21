/* Board setup functions of the drivers group, called only inside the group. */
#ifndef BOARD_H
#define BOARD_H

#include "gd32e23x.h"
#include "../include/odin3_mcu.h"

void USART2_gpio_config(void);
void adc_config(void);
void dma_config(void);
void rcu_config(void);
void timer_config(void);
void uart0_gpio_config(void);

#endif
