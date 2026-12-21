#include "../include/odin3_mcu.h"

#define REPORT_LENGTH 14            /* keys, triggers, axes */

void read_axis_data(void);

void joystick_process(void)
{
    if (send_report_enable == 0)
        return;
    if (mcu_work_mode == WORK_MODE_UPGRADE_WAIT)
        return;
    read_key();
    if (debounce) {
        read_axis_data();
        get_left_stick(&joystick_report.record.left_axis[0], &joystick_report.record.left_axis[1]);
        get_right_stick(&joystick_report.record.right_axis[0], &joystick_report.record.right_axis[1]);
    }
    sendCmdBuf(FRAME_CMD_STATUS, (const unsigned char *)&joystick_report, REPORT_LENGTH);
    if (frame_rate >= 1)
        delay_ms(frame_rate);
}
