/* Bit-banged I2C on the two KTH577X stick sensor buses. The _dual functions drive both buses in step. */
#include "i2c_kth.h"

#define BUS (*kth57cc_iic_current)
#define BUS0 kth57cc_iic_00_left
#define BUS1 kth57cc_iic_01_right

void iic_ack(void)
{
    BUS.scl_low();
    BUS.sda_out();
    BUS.sda_low();
    BUS.scl_high();
    delay_us(BUS.delay);
    BUS.scl_low();
}

void iic_ack_dual(void)
{
    BUS0.scl_low();
    BUS1.scl_low();
    BUS0.sda_out();
    BUS1.sda_out();
    BUS0.sda_low();
    BUS1.sda_low();
    BUS0.scl_high();
    BUS1.scl_high();
    delay_us(BUS.delay);
    BUS0.scl_low();
    BUS1.scl_low();
}

void iic_bus_select(uint8_t bus)
{
    if (bus == 0)
        kth57cc_iic_current = &BUS0;
    else if (bus == 1)
        kth57cc_iic_current = &BUS1;
}

void iic_nack(void)
{
    BUS.scl_low();
    BUS.sda_out();
    BUS.sda_high();
    delay_us(BUS.delay);
    BUS.scl_high();
    delay_us(BUS.delay);
    BUS.scl_low();
}

void iic_nack_dual(void)
{
    BUS0.scl_low();
    BUS1.scl_low();
    BUS0.sda_out();
    BUS1.sda_out();
    BUS0.sda_high();
    BUS1.sda_high();
    delay_us(BUS.delay);
    BUS0.scl_high();
    BUS1.scl_high();
    delay_us(BUS.delay);
    BUS0.scl_low();
    BUS1.scl_low();
}

int iic_read_byte(void)
{
    uint8_t i, receive = 0;

    BUS.sda_in();
    for (i = 8; i > 0; i--) {
        BUS.scl_low();
        delay_us(BUS.delay);
        BUS.scl_high();
        receive <<= 1;
        if (BUS.sda_read())
            receive++;
    }
    return receive;
}

void iic_read_byte_dual(uint8_t *left, uint8_t *right)
{
    uint8_t i = 8;

    BUS0.sda_in();
    BUS1.sda_in();
    while (i--) {
        *left <<= 1;
        *right <<= 1;
        BUS0.scl_low();
        BUS1.scl_low();
        BUS0.scl_high();
        BUS1.scl_high();
        if (BUS0.sda_read())
            *left |= 1;
        if (BUS1.sda_read())
            *right |= 1;
    }
}

void iic_send_byte(uint8_t txd)
{
    uint8_t t;

    BUS.sda_out();
    BUS.scl_low();
    for (t = 0; t < 8; t++) {
        if (txd & 0x80)
            BUS.sda_high();
        else
            BUS.sda_low();
        BUS.scl_high();
        delay_us(BUS.delay);
        BUS.scl_low();
        txd <<= 1;
    }
}

void iic_send_byte_dual(uint8_t txd)
{
    uint8_t t;

    BUS0.sda_out();
    BUS1.sda_out();
    BUS0.scl_low();
    BUS1.scl_low();
    for (t = 0; t < 8; t++) {
        if (txd & 0x80)
            BUS0.sda_high();
        else
            BUS0.sda_low();
        if (txd & 0x80)
            BUS1.sda_high();
        else
            BUS1.sda_low();
        BUS0.scl_high();
        BUS1.scl_high();
        delay_us(BUS.delay);
        BUS0.scl_low();
        BUS1.scl_low();
        txd <<= 1;
    }
}

void iic_start(void)
{
    BUS.sda_out();
    BUS.sda_high();
    BUS.scl_high();
    BUS.sda_low();
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    BUS.scl_low();
}

void iic_start_dual(void)
{
    BUS0.sda_out();
    BUS1.sda_out();
    BUS0.sda_high();
    BUS1.sda_high();
    BUS0.scl_high();
    BUS1.scl_high();
    BUS0.sda_low();
    BUS1.sda_low();
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    BUS0.scl_low();
    BUS1.scl_low();
}

void iic_stop(void)
{
    BUS.sda_out();
    BUS.scl_low();
    BUS.sda_low();
    delay_us(BUS.delay);
    BUS.scl_high();
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    BUS.sda_high();
}

void iic_stop_dual(void)
{
    BUS0.sda_out();
    BUS1.sda_out();
    BUS0.scl_low();
    BUS1.scl_low();
    BUS0.sda_low();
    BUS1.sda_low();
    delay_us(BUS.delay);
    BUS0.scl_high();
    BUS1.scl_high();
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    delay_us(BUS.delay);
    BUS0.sda_high();
    BUS1.sda_high();
}

uint8_t iic_wait_ack(void)
{
    uint8_t err_time = 0;

    BUS.sda_in();
    BUS.scl_high();
    while (BUS.sda_read() != 0) {
        err_time++;
        delay_us(BUS.delay);
        if (err_time > 250) {
            iic_stop();
            return 1;
        }
    }
    BUS.scl_low();
    return 0;
}

uint8_t iic_wait_ack_dual(void)
{
    uint8_t err_time;

    BUS0.sda_in();
    BUS0.scl_high();
    err_time = 0;
    while (BUS0.sda_read()) {
        delay_us(BUS.delay);
        err_time++;
        if (err_time > 250) {
            kth57cc_iic_current = &BUS0;
            iic_stop();
            return 1;
        }
    }
    BUS0.scl_low();
    BUS1.sda_in();
    BUS1.scl_high();
    while (BUS1.sda_read()) {
        delay_us(BUS.delay);
        err_time++;
        if (err_time > 250) {
            kth57cc_iic_current = &BUS1;
            iic_stop();
            return 1;
        }
    }
    BUS1.scl_low();
    return 0;
}
