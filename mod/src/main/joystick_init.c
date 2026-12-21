#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"

#define REPORT_AXIS_INITIAL 1500    /* stick axes of the report before the first sensor read */

/* report to Android: keys, two triggers, left x/y, right x/y (struct stick_record) */
joystick_report_t joystick_report __attribute__((aligned(4)));

static void key_pin_init(uint32_t gpio_periph, uint32_t pin)
{
    gpio_mode_set(gpio_periph, GPIO_MODE_INPUT, GPIO_PUPD_PULLUP, pin);
    gpio_output_options_set(gpio_periph, GPIO_OTYPE_OD, GPIO_OSPEED_50MHZ, pin);
}

void joystick_init(void)
{
    key_pin_init(GPIOA, BIT(11));
    key_pin_init(GPIOA, BIT(12));
    key_pin_init(GPIOA, BIT(15));
    key_pin_init(GPIOB, BIT(3));
    key_pin_init(GPIOA, BIT(7));
    key_pin_init(GPIOB, BIT(1));
    key_pin_init(GPIOA, BIT(6));
    key_pin_init(GPIOB, BIT(0));
    key_pin_init(GPIOA, BIT(9));
    key_pin_init(GPIOA, BIT(10));
    key_pin_init(GPIOB, BIT(2));
    key_pin_init(GPIOA, BIT(8));
    key_pin_init(GPIOB, BIT(4));
    key_pin_init(GPIOB, BIT(7));
    key_pin_init(GPIOB, BIT(5));
    key_pin_init(GPIOB, BIT(8));
    key_pin_init(GPIOA, BIT(13));
    key_pin_init(GPIOA, BIT(14));
    joystick_report.word[0] = 0;
    joystick_report.word[1] = 0;
    joystick_report.word[2] = 0;
    joystick_report.word[3] = REPORT_AXIS_INITIAL;
    joystick_report.word[4] = REPORT_AXIS_INITIAL;
    joystick_report.word[5] = REPORT_AXIS_INITIAL;
    joystick_report.word[6] = REPORT_AXIS_INITIAL;
}
