#include "../drivers/gd32e23x.h"
#include <arm_acle.h>

/* GD32E23x misc.c with the CMSIS NVIC helpers it inlines (ARMv8-M baseline, 2 priority bits) */


#define NVIC_PRIO_BITS 2u
typedef struct {
    volatile uint32_t ISER[1];
    uint32_t RESERVED0[31];
    volatile uint32_t ICER[1];
    uint32_t RESERVED1[31];
    volatile uint32_t ISPR[1];
    uint32_t RESERVED2[31];
    volatile uint32_t ICPR[1];
    uint32_t RESERVED3[31];
    uint32_t RESERVED4[64];
    volatile uint32_t IP[8];
} NVIC_Type;

typedef struct {
    volatile uint32_t CPUID;
    volatile uint32_t ICSR;
    uint32_t RESERVED0;
    volatile uint32_t AIRCR;
    volatile uint32_t SCR;
    volatile uint32_t CCR;
    uint32_t RESERVED1;
    volatile uint32_t SHP[2];
    volatile uint32_t SHCSR;
} SCB_Type;

#define NVIC ((NVIC_Type *)0xE000E100u)
#define SCB ((SCB_Type *)0xE000ED00u)
#define SCB_VTOR (*(uint32_t *volatile *)0xE000ED08u)
#define SCB_AIRCR (*(volatile uint32_t *)0xE000ED0Cu)
#define BIT_SHIFT(IRQn) ((((uint32_t)(int32_t)(IRQn)) & 0x03u) * 8u)
#define SHP_IDX(IRQn) (((((uint32_t)(int32_t)(IRQn)) & 0x0Fu) - 8u) >> 2u)
#define IP_IDX(IRQn) (((uint32_t)(int32_t)(IRQn)) >> 2u)

static inline void NVIC_SetPriority(IRQn_Type IRQn, uint32_t priority)
{
    if ((int32_t)(IRQn) >= 0) {
        NVIC->IP[IP_IDX(IRQn)] = ((uint32_t)(NVIC->IP[IP_IDX(IRQn)] & ~(0xFFu << BIT_SHIFT(IRQn))) |
            (((priority << (8u - NVIC_PRIO_BITS)) & (uint32_t)0xFFu) << BIT_SHIFT(IRQn)));
    } else {
        SCB->SHP[SHP_IDX(IRQn)] = ((uint32_t)(SCB->SHP[SHP_IDX(IRQn)] & ~(0xFFu << BIT_SHIFT(IRQn))) |
            (((priority << (8u - NVIC_PRIO_BITS)) & (uint32_t)0xFFu) << BIT_SHIFT(IRQn)));
    }
}

static inline void NVIC_EnableIRQ(IRQn_Type IRQn)
{
    if ((int32_t)(IRQn) >= 0)
        NVIC->ISER[0] = (uint32_t)(1u << (((uint32_t)IRQn) & 0x1Fu));
}

void nvic_irq_enable(uint8_t nvic_irq, uint8_t nvic_irq_priority)
{
    NVIC_SetPriority((IRQn_Type)(int8_t)nvic_irq, (uint32_t)nvic_irq_priority);
    NVIC_EnableIRQ((IRQn_Type)(int8_t)nvic_irq);
}

void nvic_system_reset(void)
{
    __dsb(0xF);
    SCB_AIRCR = 0x05FA0004u;
    __dsb(0xF);
    for (;;)
        __nop();
}

void nvic_vector_table_set(uint32_t nvic_vict_tab, uint32_t offset)
{
    *SCB_VTOR = nvic_vict_tab | (offset & NVIC_VECTTAB_OFFSET_MASK);
}
