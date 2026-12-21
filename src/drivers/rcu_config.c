/* Clock setup for the stick ADC, in the form of rcu_config() of the GigaDevice
   GD32E23x ADC examples. */
#include "board.h"

void rcu_config(void)
{
    rcu_periph_clock_enable(RCU_GPIOA);
    rcu_periph_clock_enable(RCU_GPIOB);
    rcu_periph_clock_enable(RCU_ADC);
    rcu_adc_clock_config(RCU_ADCCK_APB2_DIV6);
}
