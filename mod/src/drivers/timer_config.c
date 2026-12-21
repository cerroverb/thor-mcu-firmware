/* TIMER2 time base, in the form of timer_config() of the GigaDevice GD32E23x
   timer examples: prescaler 71, period 10, update interrupt. */
#include "board.h"

void timer_config(void)
{
    timer_parameter_struct timer_initpara;

    nvic_irq_enable(TIMER2_IRQn, 0);
    rcu_periph_clock_enable(RCU_TIMER2);
    timer_deinit(TIMER2);
    timer_struct_para_init(&timer_initpara);
    timer_initpara.prescaler         = 71;
    timer_initpara.alignedmode       = TIMER_COUNTER_EDGE;
    timer_initpara.counterdirection  = TIMER_COUNTER_UP;
    timer_initpara.period            = 10;
    timer_initpara.clockdivision     = TIMER_CKDIV_DIV1;
    timer_initpara.repetitioncounter = 0;
    timer_init(TIMER2, &timer_initpara);
    timer_interrupt_enable(TIMER2, TIMER_INT_UP);
    timer_enable(TIMER2);
    mcu_time_ms = 0;
}
