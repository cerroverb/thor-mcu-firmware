/* Stick sensor sampling and the two 128-sample ADC averages. */
#include "i2c_kth.h"
#include "../include/odin3_mcu.h"

#define ADC_SAMPLES 128
/* Second averaging stage, length 0 in this firmware: the slot counter always returns to 0 and every
   128-sample average is used directly. The clamp form below reproduces the firmware code; the vendor's
   exact expression is unknown. */
#define ADC_AVERAGES 0

/* per channel: next sample index, current output, next slot of window_means, the samples, the window means */
int data_filter_adc0_index;
int data_filter_adc0_result;
int data_filter_adc0_slot;
int data_filter_adc0_window[ADC_SAMPLES];
int data_filter_adc0_window_means[1];
int data_filter_adc1_index;
int data_filter_adc1_result;
int data_filter_adc1_slot;
int data_filter_adc1_window[ADC_SAMPLES];
int data_filter_adc1_window_means[1];

int data_filter_adc0(int sample)
{
    int i;
    int sum;
    int slot;

    data_filter_adc0_window[data_filter_adc0_index] = sample;
    if (data_filter_adc0_index >= ADC_SAMPLES - 1)
        data_filter_adc0_index = 0;
    else
        data_filter_adc0_index++;
    if (data_filter_adc0_index == 0) {
        sum = 0;
        for (i = 0; i < ADC_SAMPLES; i++)
            sum += data_filter_adc0_window[i];
        data_filter_adc0_window_means[data_filter_adc0_slot] = sum / ADC_SAMPLES;
        slot = data_filter_adc0_slot;
        data_filter_adc0_slot = (slot < ADC_AVERAGES - 1 ? slot : ADC_AVERAGES - 1) + 1;
        if (slot >= ADC_AVERAGES - 1)
            data_filter_adc0_result = data_filter_adc0_window_means[0];
    }
    return data_filter_adc0_result;
}

int data_filter_adc1(int sample)
{
    int i;
    int sum;
    int slot;

    data_filter_adc1_window[data_filter_adc1_index] = sample;
    if (data_filter_adc1_index >= ADC_SAMPLES - 1)
        data_filter_adc1_index = 0;
    else
        data_filter_adc1_index++;
    if (data_filter_adc1_index == 0) {
        sum = 0;
        for (i = 0; i < ADC_SAMPLES; i++)
            sum += data_filter_adc1_window[i];
        data_filter_adc1_window_means[data_filter_adc1_slot] = sum / ADC_SAMPLES;
        slot = data_filter_adc1_slot;
        data_filter_adc1_slot = (slot < ADC_AVERAGES - 1 ? slot : ADC_AVERAGES - 1) + 1;
        if (slot >= ADC_AVERAGES - 1)
            data_filter_adc1_result = data_filter_adc1_window_means[0];
    }
    return data_filter_adc1_result;
}

