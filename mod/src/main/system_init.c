#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"

/* system_gd32e23x.c (GigaDevice GD32E23x firmware library) with the system_clock_config it inlines */

/* CMSIS core clock: HXTAL 12 MHz x 6 */
uint32_t SystemCoreClock = 72000000;

#define RCU_CFG0_RESET_MASK 0xF700FFF3u     /* SCS AHBPSC APB1PSC APB2PSC ADCPSC CKOUTSEL CKOUTDIV PLLDV */
#define RCU_CFG0_PLL_MASK 0x883D0000u       /* PLLSEL PLLMF PLLMF4 PLLDV */
#define RCU_CTL0_RESET_MASK 0x010D0000u     /* HXTALEN CKMEN PLLEN HXTALBPS */
#define RCU_CFG2_USART0SEL_ADCSEL 0x00000103u
#define VECT_TAB_OFFSET 0u


static void system_clock_config(void)
{
    uint32_t timeout = 0U;
    uint32_t stab_flag = 0U;

    RCU_CTL0 |= RCU_CTL0_HXTALEN;
    do {
        timeout++;
        stab_flag = (RCU_CTL0 & RCU_CTL0_HXTALSTB);
    } while ((0U == stab_flag) && (HXTAL_STARTUP_TIMEOUT != timeout));
    if (0U == (RCU_CTL0 & RCU_CTL0_HXTALSTB)) {
        while (1) {
        }
    }
    FMC_WS &= ~FMC_WS_WSCNT;
    FMC_WS |= WS_WSCNT_2;
    RCU_CFG0 |= RCU_AHB_CKSYS_DIV1;
    RCU_CFG0 |= RCU_APB2_CKAHB_DIV1;
    RCU_CFG0 |= RCU_APB1_CKAHB_DIV1;
    RCU_CFG0 &= ~RCU_CFG0_PLL_MASK;
    RCU_CFG0 |= (RCU_PLLSRC_HXTAL | RCU_PLL_MUL6);
    RCU_CTL0 |= RCU_CTL0_PLLEN;
    while (0U == (RCU_CTL0 & RCU_CTL0_PLLSTB)) {
    }
    RCU_CFG0 &= ~RCU_CFG0_SCS;
    RCU_CFG0 |= RCU_CKSYSSRC_PLL;
    while (0U == (RCU_CFG0 & RCU_SCSS_PLL)) {
    }
}

void SystemInit(void)
{
    RCU_CTL0 |= RCU_CTL0_IRC8MEN;
    while (0U == (RCU_CTL0 & RCU_CTL0_IRC8MSTB)) {
    }
    RCU_CFG0 &= ~RCU_CFG0_RESET_MASK;
    RCU_CFG0 &= ~RCU_CFG0_PLL_MASK;
    RCU_CTL0 &= ~RCU_CTL0_RESET_MASK;
    RCU_CFG1 &= ~RCU_CFG1_PREDV;
    RCU_CFG2 &= ~RCU_CFG2_USART0SEL_ADCSEL;
    RCU_CFG2 &= ~RCU_CFG2_IRC28MDIV;
    RCU_CFG2 &= ~RCU_CFG2_ADCPSC2;
    RCU_CTL1 &= ~RCU_CTL1_IRC28MEN;
    RCU_INT = 0x00000000U;
    system_clock_config();
    nvic_vector_table_set(NVIC_VECTTAB_FLASH, VECT_TAB_OFFSET);
}
