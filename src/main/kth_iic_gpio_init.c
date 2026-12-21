#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"

/* the two bit-banged I2C buses of the stick sensors: PA0/PA1 and PA4/PA5 */
void kth_iic_gpio_init(void)
{
    rcu_periph_clock_enable(RCU_GPIOA);
    gpio_mode_set(GPIOA, GPIO_MODE_OUTPUT, GPIO_PUPD_PULLUP, BIT(0) | BIT(1));
    gpio_output_options_set(GPIOA, GPIO_OTYPE_PP, GPIO_OSPEED_50MHZ, BIT(0) | BIT(1));
    gpio_mode_set(GPIOA, GPIO_MODE_OUTPUT, GPIO_PUPD_PULLUP, BIT(4) | BIT(5));
    gpio_output_options_set(GPIOA, GPIO_OTYPE_PP, GPIO_OSPEED_50MHZ, BIT(4) | BIT(5));
}
