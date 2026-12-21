#include "../drivers/gd32e23x.h"
#include "../include/odin3_mcu.h"

/* first two bytes of the report to Android: one bit per button, 1 = pressed (pins are active low) */

void read_key(void)
{
    joystick_report.record.keys_low.dpad_up = (gpio_input_bit_get(GPIOA, BIT(9)) == RESET);
    joystick_report.record.keys_low.dpad_down = (gpio_input_bit_get(GPIOA, BIT(10)) == RESET);
    joystick_report.record.keys_low.dpad_left = (gpio_input_bit_get(GPIOB, BIT(2)) == RESET);
    joystick_report.record.keys_low.dpad_right = (gpio_input_bit_get(GPIOA, BIT(8)) == RESET);
    joystick_report.record.keys_low.east = (gpio_input_bit_get(GPIOA, BIT(11)) == RESET);
    joystick_report.record.keys_low.south = (gpio_input_bit_get(GPIOA, BIT(12)) == RESET);
    joystick_report.record.keys_low.north = (gpio_input_bit_get(GPIOA, BIT(15)) == RESET);
    joystick_report.record.keys_low.west = (gpio_input_bit_get(GPIOB, BIT(3)) == RESET);
    joystick_report.record.keys_high.tl = (gpio_input_bit_get(GPIOA, BIT(7)) == RESET);
    joystick_report.record.keys_high.tr = (gpio_input_bit_get(GPIOB, BIT(1)) == RESET);
    joystick_report.record.keys_high.select = (gpio_input_bit_get(GPIOB, BIT(5)) == RESET);
    joystick_report.record.keys_high.start = (gpio_input_bit_get(GPIOB, BIT(8)) == RESET);
    joystick_report.record.keys_high.thumbl = (gpio_input_bit_get(GPIOA, BIT(13)) == RESET);
    joystick_report.record.keys_high.thumbr = (gpio_input_bit_get(GPIOA, BIT(14)) == RESET);
    joystick_report.record.keys_high.mode = (gpio_input_bit_get(GPIOB, BIT(4)) == RESET);
    joystick_report.record.keys_high.back = (gpio_input_bit_get(GPIOB, BIT(7)) == RESET);
}
