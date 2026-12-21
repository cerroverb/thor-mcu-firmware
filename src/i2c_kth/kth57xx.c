/* KTH57XX Hall stick sensors (Thor), one per stick, each on its own bit-banged I2C bus. Names follow the
   Conntek KTH57XX sample driver; the _syn functions drive both buses in step. */
#include <stdint.h>
#include "iic.h"

int printf(const char *format, ...);
int Timer_GetFlag(uint8_t mask);
extern volatile uint32_t mcu_time_ms;

#define LOGE(fmt, ...) do { printf("E:%s(%d) " fmt, __func__, __LINE__, ##__VA_ARGS__); printf("\r\n"); } while (0)

#define I2C_BASE_ADDR 0x68
#define I2C_READ 0x01
#define TIME_FLAG_5 0x02u
#define TIME_FLAG_10 0x04u
#define TIME_FLAG_25 0x08u

/* commands */
#define DATA_READ 0x40
#define IDLE 0x80
#define WRITE_REGISTER 0x60
#define AXIS_ZYXT 0x0f
#define DATA_READ_BYTES 9               /* status byte and four 16-bit results (T, X, Y, Z) */

/* registers */
#define REG_28 28
#define REG_29 29
#define REG_30 30

uint8_t axis_data_left[DATA_READ_BYTES];
uint8_t axis_data_right[DATA_READ_BYTES];
uint8_t chip_addr;

uint8_t KTH57XXModeCOM(uint8_t *com, uint8_t num);
uint8_t KTH57XXModeCOM_syn(uint8_t *com, uint8_t num);
uint8_t KTH57XXReadData_syn(uint8_t num);
uint8_t KTH57XXReadSta(uint8_t *sta);
void KTH57XXRegInitial(uint8_t right);

uint8_t KTH57XXDataRead_syn(void)
{
    uint8_t com = DATA_READ | AXIS_ZYXT;
    uint8_t readLen = DATA_READ_BYTES;

    KTH57XXModeCOM_syn(&com, 1);
    KTH57XXReadData_syn(readLen);
    return readLen;
}

static uint8_t KTH57XXIdle(void)
{
    uint8_t com = IDLE;
    uint8_t sta;

    KTH57XXModeCOM(&com, 1);
    KTH57XXReadSta(&sta);
    return sta;
}

void KTH57XXInitial(uint8_t A1, uint8_t A0, uint8_t right)
{
    while (!Timer_GetFlag(TIME_FLAG_5))
        ;
    chip_addr = I2C_BASE_ADDR | (A1 ? 2 : 0) | (A0 ? 1 : 0);
    chip_addr = chip_addr << 1;
    KTH57XXIdle();
    KTH57XXRegInitial(right);
}

#line 219
uint8_t KTH57XXModeCOM(uint8_t *com, uint8_t num)
{
    uint8_t i;

    iic_start();
    iic_send_byte(chip_addr);
    if (iic_wait_ack()) {
        iic_stop();
        LOGE("iic getack error");
        return 1;
    }
    for (i = 0; i < num; i++) {
        iic_send_byte(com[i]);
        if (iic_wait_ack()) {
            iic_stop();
            LOGE("iic getack error");
            return 1;
        }
    }
    return 0;
}

#line 242
uint8_t KTH57XXModeCOM_syn(uint8_t *com, uint8_t num)
{
    uint8_t i;

    iic_start_dual();
    iic_send_byte_dual(chip_addr);
    if (iic_wait_ack_dual()) {
        iic_stop_dual();
        LOGE("iic getack error");
        return 1;
    }
    for (i = 0; i < num; i++) {
        iic_send_byte_dual(com[i]);
        if (iic_wait_ack_dual()) {
            iic_stop_dual();
            LOGE("iic getack error");
            return 1;
        }
    }
    iic_stop_dual();
    return 0;
}

#line 317
uint8_t KTH57XXReadData_syn(uint8_t num)
{
    uint8_t i;

    iic_start_dual();
    iic_send_byte_dual(chip_addr | I2C_READ);
    if (iic_wait_ack_dual()) {
        iic_stop_dual();
        LOGE("iic getack error");
        return 1;
    }
    for (i = 0; i < num; i++) {
        if (i == num - 1) {
            iic_read_byte_dual(&axis_data_left[i], &axis_data_right[i]);
            iic_nack_dual();
        } else {
            iic_read_byte_dual(&axis_data_left[i], &axis_data_right[i]);
            iic_ack_dual();
        }
    }
    iic_stop_dual();
    return 0;
}

uint8_t KTH57XXReadSta(uint8_t *sta)
{
    uint8_t ret = 1;

    iic_start();
    iic_send_byte(chip_addr | I2C_READ);
    if (iic_wait_ack() == 0) {
        *sta = iic_read_byte();
        iic_nack();
        ret = 0;
    }
    iic_stop();
    return ret;
}

static void KTH57XXWriteRegister(uint16_t writeData, uint8_t Register, uint8_t *sta)
{
    uint8_t com[4];

    com[0] = WRITE_REGISTER;
    com[1] = writeData >> 8;
    com[2] = writeData & 0xff;
    com[3] = Register << 2;
    KTH57XXModeCOM(com, 4);
    KTH57XXReadSta(sta);
}

void KTH57XXRegInitial(uint8_t right)
{
    uint8_t sta;

    KTH57XXWriteRegister(0x1444, REG_28, &sta);
    if (right) {
        KTH57XXWriteRegister(0x8000, REG_30, &sta);
        KTH57XXWriteRegister(0x2000, REG_29, &sta);
    } else {
        KTH57XXWriteRegister(0x8000, REG_30, &sta);
        KTH57XXWriteRegister(0xe000, REG_29, &sta);
    }
}

#define KTH57XX_CMD_RESET 0x2f

int init_kth57xx(uint8_t side)
{
    uint8_t cmd;
    uint8_t status;
    int fail = 1;

    while (!Timer_GetFlag(TIME_FLAG_25))
        ;
    KTH57XXInitial(0, 0, side);
    while (!Timer_GetFlag(TIME_FLAG_5))
        ;
    cmd = KTH57XX_CMD_RESET;
    KTH57XXModeCOM(&cmd, 1);
    if (KTH57XXReadSta(&status) == 0 && status != 0) {
#line 359
        printf("E:%s(%d) KTH57XXInitial init success sta=0x%x C%d", __func__, __LINE__, status, mcu_time_ms);
        printf("\r\n");
        fail = 0;
    } else {
#line 361
        printf("E:%s(%d) KTH57XXInitial init error sta=0x%x C%d", __func__, __LINE__, status, mcu_time_ms);
        printf("\r\n");
    }
    while (!Timer_GetFlag(TIME_FLAG_10))
        ;
    return fail;
}
