#include "../include/odin3_mcu.h"
#if MOD_LINK_SPEED
#include "../link/link_speed.h"
#endif
#if MOD_KEY_FAST
#include "../keys/key_fast.h"
#endif

void read_axis_data(void);

void joystick_process(void)
{
    if (send_report_enable == 0)
        return;
    if (mcu_work_mode == WORK_MODE_UPGRADE_WAIT)
        return;
#if MOD_LINK_SPEED
    /* a quiet line after the switch reply lets the host UART hand the reply over at once */
    if (link_speed_switching())
        return;
#endif
#if MOD_KEY_FAST
    key_frame_window_open();
#endif
#if MOD_TX_DMA
    /* sticks read while the end of the previous frame is on the line, keys last, right before the send */
    uart1_tx_wait(MOD_TX_LEAD_BYTES);
#else
    read_key();
#endif
    if (debounce) {
        read_axis_data();
        get_left_stick(&joystick_report.record.left_axis[0], &joystick_report.record.left_axis[1]);
        get_right_stick(&joystick_report.record.right_axis[0], &joystick_report.record.right_axis[1]);
    }
#if MOD_TX_DMA
    uart1_tx_wait(0);
#endif
#if MOD_KEY_FAST
    key_report_send();
#else
#if MOD_TX_DMA
    read_key();
#endif
    sendCmdBuf(FRAME_CMD_STATUS, (const unsigned char *)&joystick_report, REPORT_LENGTH);
#endif
    if (frame_rate >= 1)
        delay_ms(frame_rate);
}
