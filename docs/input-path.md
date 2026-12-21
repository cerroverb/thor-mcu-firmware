Input path of the AYN Thor controller MCU firmware (image 09.001.01 of 2025-09-05), from the matching decompile (not published). Addresses are in the image linked at 0x08002800. Values marked "(inference)" are estimates, not measurements. docs/firmware-overview.md has the full description.

Chip and build
- GigaDevice GD32E23x class Cortex-M0, 12 MHz crystal in the library settings, PLL x6 = 72 MHz, AHB and APB at 72 MHz.
- Peripheral code is the GigaDevice GD32E23x firmware library V1.0.0 (BSD-3-Clause), the release in github.com/KemGong/GD32_TIMER2_PWM_DMA. The vendor code is the same code base as the Odin 3 image.
- Arm Compiler 6.18, armclang -Os -fshort-enums -fshort-wchar -g, armlink with microlib. The decompile rebuilds the image byte for byte (docs/BUILD.md).

Report loop (main 0x08005048, joystick_process 0x08004fa4)
- After Android sends set_parameter (sub-command 0x05 with debounce and frame_rate as big-endian 32-bit values), reports are on (send_report_enable = 1). Sub-command 0x07 sets mcu_work_mode (2 stops reports), 0x09 = 1 mutes every frame (uart_frame_mute). There is no calibration mode.
- frame_rate is a wait. 0 sends one report on every main loop pass, N >= 1 waits N ms after each report, -1 paces reports by the 10 ms time flag. Armada sends 0 on the Thor (report-period 0 in its device tree).
- debounce is a stick and trigger deadband in raw counts. 0 skips the analog reads. Armada sends 6.
- One report is sendCmdBuf(2, joystick_report, 14), a 23-byte frame (9 bytes of header and checksum plus the payload), sent by write_frame (0x080060b8) byte by byte on USART1 (0x40004400, PA2/PA3, 115200 8N1), polling TBE before each byte. The CPU waits for the whole frame.
- Payload keys (2 bytes), triggers ADC channel 6 and 8, left x, left y, right x, right y (16-bit LE).

Inputs
- Buttons. 16 GPIO inputs, active low with pull-ups, read once per report by read_key (0x08005774). No debounce. The pins and bit order are those of the Odin 3.
  Byte 0 is PA9 PA10 PB2 PA8 PA15 PB3 PA11 PA12. Byte 1 is PA7 PB1 PB5 PB8 PA13 PA14 PB4 PB7.
- Sticks. Two KTH57XX Hall sensors on two GPIO bit-banged I2C buses (kth57cc_iic_00_left PA0 SCL / PA1 SDA, kth57cc_iic_01_right PA4 / PA5, address byte 0xD0). One read serves both sensors in step (read_axis_data 0x08005758, KTH57XXDataRead_syn 0x08003256), command 0x4F with a stop, then 9 bytes read, no wait in between. Half-bit delay delay_us(1), and no delay at all inside a read byte.
- Stick math. get_left_stick (0x08004238) and get_right_stick (0x080043f0) turn an angle word and two field words into x and y with atan, sin, sin and cos in double precision per stick, a three-part response curve and a scale of 2400. A new value is reported only when it moved more than debounce, or during the first 200 updates after boot.
- Triggers. PA6 and PB0 on the ADC, started by TIMER2 (prescaler 71, period 10, a trigger every 11 us, 90.9 kHz) with DMA. ADC_CMP_IRQHandler feeds data_filter_adc0 and data_filter_adc1, which replace their output with the mean of 128 samples once per 128 conversions. A trigger value changes about every 7 ms (inference, conversion time from the datasheet formula).

Time per report
- UART. 230 bits = 2.0 ms on the line, about 1.8 ms of CPU waiting.
- Stick math. About three quarters of the instructions of a report (inference, emulator model in mod/test/run_tests.py).
- Stick I2C. About 0.5 ms (inference, same model).
- Interrupts (TIMER2 at 90.9 kHz, ADC, SysTick at 10 kHz). About 20 percent of the CPU (inference, same model).
- Measured on the Thor 214 to 216 reports/s, about 4.6 ms per report (docs/device-tests/2026-12-20-thor-stock-report-rate.md).

Levers for a higher report rate, all built in mod/ and measured on the Thor (docs/device-tests/2026-12-20-thor-flash-steps.md)
1. Overlap. Send the frame by DMA so the work of the next report runs while the line is busy (change 2), 253 to 256 reports/s at 115200.
2. Baud rate. 115200 is the hard floor of 2.0 ms per 23-byte frame. Change 3 (host request 0xF1, fallback to 115200) with the driver side in cerroverb/armada-rsinput patch 1326 (link_baud), 335 to 336 reports/s at 1000000 baud.
3. Stick math. Change 7 computes the same int16 values in fixed point and falls back to the stock code where it cannot prove the result, 945 to 946 reports/s at 1000000 baud.
4. Faster I2C. Not built. In the emulator model the stock bus phases are already shorter than those of the read that runs on the Odin 3, so no shorter read has a margin shown on the Thor (inference).
