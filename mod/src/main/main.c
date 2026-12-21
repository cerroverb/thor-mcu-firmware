#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"
#if MOD_RECOVERY
#include "../recovery/recovery.h"
#endif
#if MOD_LINK_SPEED
#include "../link/link_speed.h"
#endif

char mcu_fw_version[48];

#define SCB_VTOR (*(volatile unsigned int *)0xE000ED08u)
#define APP_BASE 0x08002800u        /* application vector table, behind the bootloader and its info page */
#define FW_VERSION_FORMAT "V%02d.09.001.01 2025-09-05 10:35:50"

void init_joystock(int side);

int main(void)
{
    SCB_VTOR = APP_BASE;
    rcu_periph_clock_enable(RCU_GPIOA);
    rcu_periph_clock_enable(RCU_GPIOB);
    systick_init();
    uart0_config();
    uart1_config();
    __builtin_arm_wsr("primask", 0);
    joystick_init();
    sprintf(mcu_fw_version, FW_VERSION_FORMAT, (uint8_t)get_app_version());
    adc_init();
    while (!Timer_GetFlag(TIME_FLAG_25))
        ;
    kth_iic_gpio_init();
    init_joystock(SENSOR_LEFT);
    init_joystock(SENSOR_RIGHT);
#line 99
    printf("E:%s(%d) %s", __func__, __LINE__, mcu_fw_version);
    printf("\r\n");
    while (!Timer_GetFlag(TIME_FLAG_10))
        ;
    while (1) {
#if MOD_RECOVERY
        recovery_poll();
#endif
#if MOD_LINK_SPEED
        link_speed_poll();
#endif
        if (frame_rate >= 0)
            joystick_process();
        waiting_queue_process();
        if (Timer_GetFlag(TIME_FLAG_10) && frame_rate == FRAME_RATE_TIMED)
            joystick_process();
        if (Timer_GetFlag(TIME_FLAG_500)) {
            if (mcu_work_mode == WORK_MODE_UPGRADE_WAIT)
                sendCmdData0(FRAME_CMD_COMMOD, COMMOD_WORK_MODE);
            if (send_report_enable == 0)
                sendCmdData0(FRAME_CMD_COMMOD, COMMOD_NOP);
        }
        if (Timer_GetFlag(TIME_FLAG_1000)) {
#line 134
            printf("E:%s(%d) C%d S%d D%d F%d", __func__, __LINE__, mcu_time_ms, send_report_enable, debounce, mcu_work_mode);
            printf("\r\n");
        }
    }
}

/* second user of the version format, not in the image (removed by armlink); it keeps the string in .rodata as in the firmware */
void fw_version_print(void)
{
    printf(FW_VERSION_FORMAT, (uint8_t)get_app_version());
}
