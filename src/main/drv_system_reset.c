#include "../include/odin3_mcu.h"
#include "../drivers/gd32e23x.h"

void drv_system_reset(void)
{
#line 63
    printf("E:%s(%d) wait reboot!", __func__, __LINE__);
    printf("\r\n");
    nvic_system_reset();
}

/* second user of the line end, not in the image (removed by armlink); it keeps "\r" in .rodata as in the firmware */
void drv_system_newline(void)
{
    printf("\r\n");
}
