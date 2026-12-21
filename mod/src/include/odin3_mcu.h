/* Firmware functions that are called from another source file, declared with the signatures of
   their definitions. The GD32E23x library functions are declared by src/drivers/gd32e23x.h. */
#ifndef ODIN3_MCU_H
#define ODIN3_MCU_H

#include <stddef.h>
#include <stdint.h>
#include "mod_config.h"

/* Buttons, one bit each, 1 = pressed (read_key). Bit names are the button codes the Linux rsinput driver
   (drivers/input/joystick/rsinput.c, keymap[]) gives to bits 0 to 15 of the first two report bytes. */
struct keys_low {
    uint8_t dpad_up : 1;
    uint8_t dpad_down : 1;
    uint8_t dpad_left : 1;
    uint8_t dpad_right : 1;
    uint8_t north : 1;
    uint8_t west : 1;
    uint8_t east : 1;
    uint8_t south : 1;
};

struct keys_high {
    uint8_t tl : 1;
    uint8_t tr : 1;
    uint8_t select : 1;
    uint8_t start : 1;
    uint8_t thumbl : 1;
    uint8_t thumbr : 1;
    uint8_t mode : 1;
    uint8_t back : 1;
};

/* frame head A5 D3 5A 3D (FRAME_HEAD_1 to FRAME_HEAD_4 in the Linux rsinput driver), as one little endian word */
#define FRAME_HEAD_1 0xA5
#define FRAME_HEAD_2 0xD3
#define FRAME_HEAD_3 0x5A
#define FRAME_HEAD_4 0x3D
#define FRAME_HEADER 0x3D5AD3A5u
#define FRAME_SEQ 4                 /* byte offsets in a frame */
#define FRAME_CMD 5
#define FRAME_LEN_L 6
#define FRAME_LEN_H 7
#define FRAME_DATA 8
#define FRAME_OVERHEAD 9            /* head, seq, cmd, length and checksum */

/* Frame commands of the Android link, named as in the Linux rsinput driver (CMD_COMMOD, CMD_STATUS) */
#define FRAME_CMD_COMMOD 0x01
#define FRAME_CMD_STATUS 0x02

/* Sub-commands of FRAME_CMD_COMMOD frames (payload[0]). VERSION and SET_PAR as in the Linux rsinput driver
   (DATA_COMMOD_*), NOP, APP_SIZE, TRANSMIT_STATE and UPGRADE_START as in the ThorOS docs/PROTOCOL.md legacy table. */
#define COMMOD_NOP 0x01
#define COMMOD_VERSION 0x02
#define COMMOD_SET_PAR 0x05
#define COMMOD_APP_SIZE 0x06
#define COMMOD_WORK_MODE 0x07
#define COMMOD_TEST 0x08
#define COMMOD_TRANSMIT_STATE 0x09
#define COMMOD_CAL_LEFT 0xA0            /* data[1] != 0 starts, 0 ends left stick calibration */
#define COMMOD_CAL_RIGHT 0xA1
#define COMMOD_CAL_LEFT_CENTER 0xA2
#define COMMOD_CAL_LEFT_POINTS 0xA3
#define COMMOD_CAL_RIGHT_CENTER 0xA5
#define COMMOD_CAL_RIGHT_POINTS 0xA6
#define COMMOD_UPGRADE_START 0xE9

/* stick sensors: index 0 is the left stick (I2C bus kth57cc_iic_00_left), 1 the right stick */
#define SENSOR_LEFT 0
#define SENSOR_RIGHT 1

/* ADC channels of the triggers: PA6 left, PB0 right (report trigger[0] and trigger[1]) */
#define ADC_CHANNEL_TRIGGER_LEFT 6
#define ADC_CHANNEL_TRIGGER_RIGHT 8

/* report payload to Android (14 or 26 bytes are sent) */
struct stick_record {
    struct keys_low keys_low;   /* +0x00, read_key */
    struct keys_high keys_high; /* +0x01 */
    uint16_t trigger[2];        /* +0x02, left (ADC channel 6) and right (channel 8) */
    int16_t left_axis[2];       /* +0x06 */
    int16_t right_axis[2];      /* +0x0a */
};
#define REPORT_LENGTH 14            /* keys, triggers, axes */

/* KTH577X registers used by this firmware. Names follow the use in processWriteCalibration and restore_sensor_data
   (the datasheet was not available); every register is a 16-bit word, a read or write gives a word count. */
#define KTH577X_REG_FIRST 0x01          /* first register of the boot read (0x01 to 0x04) */
#define KTH577X_REG_SETUP 0x04
#define SETUP_LEFT_BITS 0xC0            /* KTH577X_REG_SETUP high byte: set for the left sensor, cleared for the right */
#define SETUP_LOW_BITS 0x03             /* KTH577X_REG_SETUP low byte: set for both */
#define KTH577X_REG_CAL_CTRL 0x20       /* mode and ctrl bytes, written after each calibration step */
#define KTH577X_REG_CAL_VALUES 0x21     /* four values (0x21 to 0x24) */
#define KTH577X_REG_CENTER_X 0x27
#define KTH577X_REG_CENTER_Y 0x28
#define KTH577X_REG_CIRCLE 0x29         /* 12 words of circle points */
#define KTH577X_REG_ANTI 0x42           /* 12 words of anti deadzone points */
/* KTH577X_REG_CAL_CTRL low byte written after each calibration step (processWriteCalibration, restore_sensor_data) */
#define CAL_CTRL_AFTER_CENTER 0x20
#define CAL_CTRL_AFTER_CIRCLE 0x30
#define CAL_CTRL_AFTER_ANTI 0x38
#define CAL_CTRL_FINAL 0x80             /* set in the last write of processWriteCalibration, with the received mode */

/* i2c_kth: KTH577X stick sensors, I2C bus, delays and the ADC averages */
uint8_t KTH577XInit(void);
uint8_t KTH577XReadMeasureDataIIC_SINGLE(uint8_t sensor);
uint8_t KTH577XReadRaweDataIIC(uint8_t sensor);
uint8_t KTH577XReadRegAll(void);
uint8_t KTH577XReadRegIIC_SINGAL(uint8_t reg, uint8_t *reg_bytes, uint8_t len);
uint8_t KTH577XWriteRegIIC_SIGNAL(uint8_t reg, uint8_t *reg_bytes, uint8_t len);
uint8_t KTH577XWriteToEEPROM(void);
void processCalibrationData(unsigned char cmd, unsigned char *cal_data, unsigned short length);
void data_acquire(void);
int data_filter_adc0(int sample);
int data_filter_adc1(int sample);
uint8_t data_reset_all(void);
uint8_t data_set_mode(void);
void delay_ms(uint32_t ms);
void iic_bus_select(uint8_t bus);
void restore_sensor_data(uint8_t sensor);

/* main: startup, report path, stick values, time flags and the system calls */
void DMA_Config(void);
void drv_system_reset(void);
void drv_system_upgrade(void);
uint32_t get_adc_value(uint8_t channel);
uint32_t get_app_version(void);
void get_left_stick(int16_t *x, int16_t *y);
void get_right_stick(int16_t *x, int16_t *y);
void joystick_calibration(void);
void joystick_init(void);
void joystick_process(void);
void kth_iic_gpio_init(void);
void processWriteCalibration(void);
void read_key(void);
int Timer_GetFlag(uint8_t mask);

/* time flags from Timer_GetFlag, set from the SysTick tick counter */
#define TIME_FLAG_1     0x01u
#define TIME_FLAG_5     0x02u
#define TIME_FLAG_10    0x04u
#define TIME_FLAG_25    0x08u
#define TIME_FLAG_50    0x10u
#define TIME_FLAG_100   0x20u
#define TIME_FLAG_500   0x40u
#define TIME_FLAG_1000  0x80u

/* flash_erase.c: erase of the upgrade flag page */
int flash_erase(unsigned int address);

/* protocol: frames to Android and the SysTick setup */
int McuProtocolMain(unsigned char byte);
void processWaitingData(unsigned char cmd);
void sendCmdBuf(unsigned char cmd, const unsigned char *buf, unsigned short length);
void sendCmdData0(unsigned char cmd, unsigned char data0);
void systick_init(void);

/* drivers: board setup and the Android link */
void adc_init(void);
int transform_stick_data(struct stick_record *record, int side);
void uart0_config(void);
void uart1_config(void);
void uart1_send_byte(uint8_t ch);
#if MOD_TX_DMA
void uart1_tx_wait(unsigned int bytes_left);
void uart1_send_frame_dma(const uint8_t *frame, uint16_t length);
#endif
#if MOD_KEY_FAST
int uart1_tx_idle(void);
#endif
void waiting_queue_process(void);
void write_frame(uint8_t *frame, uint16_t checksum_index);

/* microlib output (debug UART through fputc) */
int printf(const char *format, ...);
int sprintf(char *buffer, const char *format, ...);

/* RAM objects used by more than one source file, one declaration each. The comment names the defining file. */

/* report buffer (main/joystick_init.c): halfword view for the initial values, field view elsewhere */
typedef union {
    uint16_t word[7];
    struct stick_record record;
} joystick_report_t;
extern joystick_report_t joystick_report __attribute__((aligned(4)));

/* stick sensor bytes (i2c_kth/kth577x.c): measurement x and y big endian (4 bytes used), raw words (6 bytes used) */
extern uint8_t axis_data_left[9];
extern uint8_t axis_data_right[9];
extern uint8_t axis_raw_left[7];
extern uint8_t axis_raw_right[7];

/* sensor calibration registers read at boot (KTH577XReadRegAll), updated by processWriteCalibration and written
   back by restore_sensor_data (main/process_write_calibration.c): registers 0x01 to 0x04 (8 bytes), 0x20 to 0x24
   (10 bytes), 0x27 on (28 bytes), 0x42 on (24 bytes) */
typedef union {
    uint8_t bytes[70];
    struct __attribute__((packed)) {
        uint8_t regs_01_04[8];
        uint8_t mode;           /* 0x08, register 0x20 */
        uint8_t ctrl;           /* 0x09 */
        uint16_t value[4];      /* 0x0a, registers 0x21 to 0x24 */
        uint32_t center;        /* 0x12, registers 0x27 and 0x28 */
        uint8_t circle[24];     /* 0x16, register 0x29 on */
        uint8_t anti[24];       /* 0x2e, register 0x42 on */
    };
} stick_cal_saved;
/* byte offsets in stick_cal_saved of the register groups read at boot (int, as the loops compare them signed) */
#define CAL_REGS_CTRL ((int)offsetof(stick_cal_saved, mode))
#define CAL_REGS_VALUES ((int)offsetof(stick_cal_saved, value))
#define CAL_REGS_CENTER ((int)offsetof(stick_cal_saved, center))
#define CAL_REGS_CIRCLE ((int)offsetof(stick_cal_saved, circle))
#define CAL_REGS_ANTI ((int)offsetof(stick_cal_saved, anti))
#define CAL_REGS_BYTES ((int)sizeof(stick_cal_saved))
extern stick_cal_saved original_left;
extern stick_cal_saved original_right;

/* Stick calibration mode bits. data_cal_active (protocol/protocol.c) is set by Android sub-commands 0xA0 (left)
   and 0xA1 (right); data_cal_setup (main/joystick_process.c) records that the matching sensor was set up for it. */
#define CAL_LEFT  0x01
#define CAL_RIGHT 0x80
#define CAL_BOTH  (CAL_LEFT | CAL_RIGHT)
typedef union {
    uint8_t all;
    struct {
        uint8_t left : 1;
        uint8_t reserved : 6;
        uint8_t right : 1;
    } bit;
} sensor_flags;
extern uint8_t data_cal_active;
extern sensor_flags data_cal_setup;

/* ADC (drivers/dma_config.c, main/adc_irq.c) */
extern uint16_t data_adc_dma_buffer[2];     /* DMA buffer, channels 6 and 8 */
extern uint32_t data_adc6_mean;             /* 128-sample mean, channel 6 (PA6) */
extern uint32_t data_adc8_mean;             /* 128-sample mean, channel 8 (PB0) */
extern uint32_t timer2_update_count;        /* TIMER2 updates (ADC conversions started) in the current second */

/* time base (main/systick.c, main/system_init.c) */
extern uint32_t SystemCoreClock;
extern volatile uint32_t mcu_time_ms;       /* ms since boot */
extern uint16_t tick_ms_pending;            /* ms steps not yet consumed by Timer_GetFlag */

/* parameters and state set from Android (protocol/protocol.c) */
extern int debounce;                        /* deadband of triggers and sticks, 0 = no analog reads */
extern int frame_rate;                      /* ms of delay after each report, -1 = one report per 10 ms */
#define FRAME_RATE_TIMED (-1)           /* reports paced by the 10 ms time flag */
extern uint8_t send_report_enable;          /* set by set_parameter */
extern uint8_t mcu_work_mode;               /* sub-command 0x07 */
extern uint8_t uart_frame_mute;             /* sub-command 0x09 */
#define WORK_MODE_UPGRADE_WAIT 2
#define FRAME_MUTED 1
/* commands the main loop answers later (waiting_queue_process) */
#define SEND_QUEUE_LENGTH 16
struct waiting_queue {
    uint8_t read;
    uint8_t write;
    uint8_t cmd[SEND_QUEUE_LENGTH];
};
extern struct waiting_queue send_queue;
extern int mcu_frame_seq;                   /* frame sequence number 1 to FRAME_SEQ_MAX (drivers/uart1_frame.c) */
#define FRAME_SEQ_MAX 255
extern char mcu_fw_version[48];             /* version string (main/main.c) */

/* Stick calibration block received from Android (processCalibrationData), written to the sensors by
   processWriteCalibration: center x and y (0x00), then 58 bytes of points: circle (0x04, 24 bytes), anti
   deadzone (0x1c, 24 bytes), mode, ctrl and four register values (0x34). 62 bytes, defined with alignment 4. */
#define CAL_POINTS_LENGTH 0x3a
struct calibration {
    uint16_t center[2];
    uint8_t points[CAL_POINTS_LENGTH];
};
extern struct calibration left_cal __attribute__((aligned(4)));
extern struct calibration right_cal __attribute__((aligned(4)));
/* request and written bytes behind each block: bit 0 center received, bit 1 points received (request);
   processWriteCalibration copies the request into written once the sensor has it */
#define CAL_REQUEST_CENTER 0x01
#define CAL_REQUEST_POINTS 0x02
extern uint8_t left_cal_request;
extern uint8_t left_cal_written;
extern uint8_t right_cal_request;
extern uint8_t right_cal_written;

#endif
