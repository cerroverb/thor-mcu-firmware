#include "../include/odin3_mcu.h"

#define UPGRADE_FLAG_PAGE 0x08002400u   /* page between bootloader and app, holds the app version word at +4 */

void drv_system_upgrade(void)
{
    flash_erase(UPGRADE_FLAG_PAGE);
    drv_system_reset();
}
