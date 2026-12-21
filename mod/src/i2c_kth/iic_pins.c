/* Pin operations of the two bit-banged I2C buses, called through iic_bus_t. */
#include "../drivers/gd32e23x.h"
#include "i2c_kth.h"

void iic00_scl_high(void) { gpio_bit_set(GPIOA, GPIO_PIN_0); }
void iic00_scl_low(void) { gpio_bit_reset(GPIOA, GPIO_PIN_0); }
void iic00_sda_high(void) { gpio_bit_set(GPIOA, GPIO_PIN_1); }
void iic00_sda_in(void) { gpio_mode_set(GPIOA, GPIO_MODE_INPUT, GPIO_PUPD_PULLUP, GPIO_PIN_1); }
void iic00_sda_low(void) { gpio_bit_reset(GPIOA, GPIO_PIN_1); }
void iic00_sda_out(void) { gpio_mode_set(GPIOA, GPIO_MODE_OUTPUT, GPIO_PUPD_PULLUP, GPIO_PIN_1); }
int iic00_sda_read(void) { return gpio_input_bit_get(GPIOA, GPIO_PIN_1); }

void iic01_scl_high(void) { gpio_bit_set(GPIOA, GPIO_PIN_4); }
void iic01_scl_low(void) { gpio_bit_reset(GPIOA, GPIO_PIN_4); }
void iic01_sda_high(void) { gpio_bit_set(GPIOA, GPIO_PIN_5); }
void iic01_sda_in(void) { gpio_mode_set(GPIOA, GPIO_MODE_INPUT, GPIO_PUPD_PULLUP, GPIO_PIN_5); }
void iic01_sda_low(void) { gpio_bit_reset(GPIOA, GPIO_PIN_5); }
void iic01_sda_out(void) { gpio_mode_set(GPIOA, GPIO_MODE_OUTPUT, GPIO_PUPD_PULLUP, GPIO_PIN_5); }
int iic01_sda_read(void) { return gpio_input_bit_get(GPIOA, GPIO_PIN_5); }

/* Initial values from the RW data image (flash 0x08007358, RAM 0x20000010); named after their name strings. */
iic_bus_t kth57cc_iic_00_left = {
    "kth57cc_iic_00_left", 0,
    iic00_scl_high, iic00_scl_low, iic00_sda_high, iic00_sda_low,
    iic00_sda_read, iic00_sda_in, iic00_sda_out, 1
};

iic_bus_t kth57cc_iic_01_right = {
    "kth57cc_iic_01_right", 0,
    iic01_scl_high, iic01_scl_low, iic01_sda_high, iic01_sda_low,
    iic01_sda_read, iic01_sda_in, iic01_sda_out, 1
};

iic_bus_t *volatile kth57cc_iic_current = &kth57cc_iic_00_left;
