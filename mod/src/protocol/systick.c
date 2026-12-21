#define SYSTICK_CTRL (*(volatile unsigned int *)0xE000E010u)
#define SYSTICK_LOAD (*(volatile unsigned int *)0xE000E014u)
#define SYSTICK_VAL (*(volatile unsigned int *)0xE000E018u)
#define SCB_SHPR3 (*(volatile unsigned int *)0xE000ED20u)

#define SYSTICK_RATE_HZ 10000u
#define SYSTICK_LOAD_RELOAD_MSK 0x00FFFFFFu
#define SYSTICK_CTRL_CLKSOURCE_TICKINT_ENABLE 7u     /* CMSIS SysTick_CTRL_CLKSOURCE_Msk | TICKINT_Msk | ENABLE_Msk */
#define SYSTICK_PRIORITY_CONFIG 3u                  /* (1 << __NVIC_PRIO_BITS) - 1, as CMSIS SysTick_Config sets it */
#if MOD_KEY_FAST
#define SYSTICK_PRIORITY 1u                         /* below USART1: a key frame sent from SysTick must not hold up a received byte */
#else
#define SYSTICK_PRIORITY 0u
#endif

#include "../include/odin3_mcu.h"

/* CMSIS NVIC_SetPriority for SysTick (priority field in SHPR3 bits 31:30 on Cortex-M0). */
static void systick_set_priority(unsigned int priority)
{
    SCB_SHPR3 = (SCB_SHPR3 & 0x00FFFFFFu) | ((priority << 6) & 0xFFu) << 24;
}

/* CMSIS SysTick_Config */
static int systick_config(unsigned int ticks)
{
    if (ticks - 1 > SYSTICK_LOAD_RELOAD_MSK)
        return 1;
    SYSTICK_LOAD = ticks - 1;
    systick_set_priority(SYSTICK_PRIORITY_CONFIG);
    SYSTICK_VAL = 0;
    SYSTICK_CTRL = SYSTICK_CTRL_CLKSOURCE_TICKINT_ENABLE;
    return 0;
}

void systick_init(void)
{
    if (systick_config(SystemCoreClock / SYSTICK_RATE_HZ))
        while (1)
            ;
    systick_set_priority(SYSTICK_PRIORITY);
}
