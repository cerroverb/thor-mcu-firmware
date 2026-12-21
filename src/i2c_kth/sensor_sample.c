/* One sample of both triggers and both stick sensors into the report buffer. */
#include "../include/odin3_mcu.h"

uint8_t KTH57XXDataRead_syn(void);

void read_axis_data(void)
{
    joystick_report.record.trigger[0] = get_adc_value(ADC_CHANNEL_TRIGGER_LEFT);
    joystick_report.record.trigger[1] = get_adc_value(ADC_CHANNEL_TRIGGER_RIGHT);
    KTH57XXDataRead_syn();
}
