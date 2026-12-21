#include "../include/mod_config.h"

void NMI_Handler(void)
{
}

#if !MOD_RECOVERY
void HardFault_Handler(void)
{
    while (1)
        ;
}
#endif

void SVC_Handler(void)
{
}

void PendSV_Handler(void)
{
}
