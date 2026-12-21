AYN Thor controller MCU application firmware, how it works (state 2026-12-21)

This describes the stock application image mcuapp_firmware.bin of the Thor (19376 bytes, linked at 0x08002800, version 09.001.01 of 2025-09-05, sha256 af2b2d2938cd79f2c14fc574790bb6798fcde9d18e2822e4bf0b8f4f964b9766) as reconstructed in a matching decompile, which is not published. build/link.sh rebuilds a byte-identical image from that source (docs/BUILD.md). Addresses are image addresses. Every statement comes from the code or from a measurement on the Thor unless it ends with "(inference)". The measurements are in docs/device-tests.

Chip and image

- GigaDevice GD32E23x class Cortex-M0 part, GD32E23x firmware library V1.0.0 for the peripherals (ADC, DMA, FMC, GPIO, RCU, TIMER, USART, misc), GD32E23x startup file V1.0.0. The library is the same release as in the Odin 3 image, and 64 Odin 3 source functions compile unchanged to the Thor bytes.
- Built with Arm Compiler 6.18 (armclang -Os -fshort-enums -fshort-wchar -g), armlink --library_type=microlib --strict with default literal pool merging, startup assembled by armasm with __MICROLIB.
- Arm microlib supplies the soft-float add, multiply, divide and conversions, the 64-bit shifts and division, printf, sprintf, puts, strlen, memcpy and memclr, and the double precision sin (0x08006fc8), cos (0x08006f10) and atan (0x08006cf4) with their kernels.
- Flash layout. A bootloader below 0x08002400 (not part of this image), a 1 KB info page at 0x08002400 whose word at 0x08002404 holds the application version, and this application from 0x08002800. The bootloader extent is inference from the erase in the upgrade path. Sub-command 0x06 answers 0x16, which reads as a 22 KB application area ending at 0x08008000 (inference).
- RAM. 0x68 bytes of initialised data at 0x20000000, 0xf98 bytes of zeroed data from 0x20000068 including a 0x800 byte stack from 0x20000800, initial stack pointer 0x20001000. The image uses only the first 4 KB of RAM.

Boot and clocks

- Reset_Handler 0x080028e0 calls SystemInit 0x08003770, then the microlib entry, which copies the initialised data and clears the rest (__scatterload 0x080030d8), then main 0x08005048.
- SystemInit is the GD32E23x one, as on the Odin 3. It resets the RCU, starts IRC8M, starts the crystal (HXTAL, the library value 12 MHz), sets 2 flash wait states, AHB, APB1 and APB2 dividers 1, PLL = HXTAL x 6 = 72 MHz as system clock, and sets VTOR to 0x08000000. SystemCoreClock is 72000000.
- main sets VTOR to 0x08002800, enables the GPIOA and GPIOB clocks, starts SysTick at 10 kHz (systick_init 0x08005b7c), sets up the debug UART (uart0_config 0x08005d80) and the Android UART (uart1_config 0x08005e4c, which also runs DMA_Config 0x080031a4), clears PRIMASK (interrupts on), sets up the key pins and the report buffer (joystick_init 0x08004d74), writes the version string into mcu_fw_version with sprintf, starts the trigger ADC (adc_init 0x08003be8, which ends with a wait for the 25 ms flag), waits for the 25 ms flag again, sets the sensor bus pins as outputs (kth_iic_gpio_init 0x08004ffc), initialises both stick sensors (init_joystock 0x08004bf4 for the left and then the right side), prints the version line, waits for the 10 ms flag and enters the main loop.
- kth_iic_gpio_init sets PA0, PA1, PA4 and PA5 as push-pull outputs with pull-up. Unlike the Odin 3 it neither drives them high nor waits 10 ms.
- The interrupts used are ADC_CMP (IRQ 12), TIMER2 (IRQ 16), USART1 (IRQ 28) and SysTick, all at priority 0, so none of them preempts another. The DMA channel 3/4 interrupt is enabled in the NVIC but has only the default handler. USART0 has an interrupt handler but the application never enables its NVIC line.

Main loop (main, loop from 0x080050c4)

1. If frame_rate >= 0, joystick_process 0x08004fa4 builds and sends one report.
2. waiting_queue_process 0x08006090 answers at most one queued Android command (processWaitingData 0x0800542c).
3. If the 10 ms flag is set and frame_rate == -1, joystick_process runs. So frame_rate -1 gives one report every 10 ms, frame_rate >= 0 gives free running reports, and frame_rate <= -2 gives no reports at all.
4. Every 500 ms, a status frame with the value 7 while mcu_work_mode == 2, and one with the value 1 while reports are not enabled (send_report_enable == 0). These are 10-byte frames.
5. Every 1000 ms a debug line on USART0 with the ms since boot, report enable, debounce and work mode.

joystick_process returns at once while send_report_enable == 0 (no set_parameter received since boot) or mcu_work_mode == 2. frame_rate starts at -1 on the Thor, but that has no effect before set_parameter, which sets it.

Time base, timers and delays

- SysTick_Handler 0x0800371c runs at 10 kHz (reload SystemCoreClock / 10000). mcu_ticks counts 100 us ticks and wraps at 60000. Every 10th tick it increments mcu_time_ms (ms since boot) and tick_ms_pending (ms not yet consumed).
- Timer_GetFlag 0x08003894 consumes one pending ms per call and keeps a ms counter cnt_ms that wraps at 1000. It sets flag bits in cnt_time_flags, 0x01 every ms, 0x02 every 5, 0x04 every 10, 0x08 every 25, 0x10 every 50, 0x20 every 100, 0x40 every 500, 0x80 every 1000 ms, and returns 1 and clears the bits when one of the requested bits is set. The loop calls it three times per pass and a pass takes about 4.6 ms on the Thor, so the 10, 500 and 1000 ms flags fall behind real time (inference from the code and the measured report rate).
- delay_ms 0x08003e88 busy waits on mcu_time_ms, so delay_ms(N) waits between N-1 and N ms.
- delay_us 0x08003eb8 is a counted loop with a volatile 16-bit index and no time base. The sensor buses call it with 1.
- TIMER2 runs at 72 MHz / 72 / 11 = 90.9 kHz (prescaler 71, period 10, timer_config 0x08005bc8). TIMER2_IRQHandler 0x08003860 clears the update flag, starts an ADC conversion by software trigger and counts in timer2_update_count. TIMER2 only paces the ADC.

Keys

- read_key 0x08005774 reads 16 GPIO inputs with pull-up, active low, once at the start of every report, with no debounce and no filter. Report byte 0, bit 0 first, is PA9, PA10, PB2, PA8, PA15, PB3, PA11, PA12. Byte 1 is PA7, PB1, PB5, PB8, PA13, PA14, PB4, PB7. PA13 and PA14 are the SWD pins. The pins are the ones of the Odin 3.
- joystick_init 0x08004d74 sets 18 pins as inputs with pull-up (the 16 keys plus PA6 and PB0, which adc_init then switches to analog), clears keys and triggers and sets the four axes to 1500.

Triggers (ADC, TIMER2, DMA, averaging)

- The same code as on the Odin 3. PA6 (ADC channel 6) and PB0 (channel 8), set up by adc_init, rcu_config 0x080056f4 (ADC clock APB2 / 6 = 12 MHz), dma_config 0x08003f2c and adc_config 0x08003ac4. Scan mode over the two channels, sample time 7.5 cycles, hardware oversampling x16 with a 4-bit shift, software trigger, results moved by DMA channel 0 in circular mode into data_adc_dma_buffer[2], end of conversion interrupt.
- ADC_CMP_IRQHandler 0x08003140 passes the two results through data_filter_adc0 0x08003da8 and data_filter_adc1 0x08003e18 into data_adc6_mean and data_adc8_mean. Each filter stores 128 samples and, every 128th call, replaces its output with the mean of those 128 samples.
- One oversampled scan of both channels takes about 53 us at 12 MHz, so a trigger value changes about every 7 ms (inference from the GD32E23x conversion time formula, not measured).
- get_adc_value 0x080041a0 returns the new value of channel 6 or 8 only when it differs from the last returned value by more than debounce, else the last returned value.

Sticks (KTH57XX Hall sensors)

- Two KTH57XX sensors, each on its own bit-banged I2C bus. Bus 0 (kth57cc_iic_00_left, PA0 SCL, PA1 SDA) and bus 1 (kth57cc_iic_01_right, PA4 SCL, PA5 SDA). The function names follow the KTH57XX sample driver of the sensor vendor. The Odin 3 has the newer KTH577X sensors with a different driver.
- Address byte 0xD0 (7-bit 0x68), computed into chip_addr at start-up (KTH57XXInitial, 0x08003274).
- The bus objects hold the pin functions (0x080046d2 to 0x08004798) and the half-bit delay 1 (the Odin 3 has 8). kth57cc_iic_current selects the bus for the single-bus functions (iic_bus_select 0x080047e4). The _dual functions (iic_start_dual 0x08004a18, iic_send_byte_dual 0x0800495c, iic_read_byte_dual 0x080048ac, iic_wait_ack_dual 0x08004b84 and the others from 0x080047a8) drive both buses in the same step. iic_read_byte_dual calls no delay at all, and the other dual functions one delay_us(1) per clock pulse. Every SDA direction change runs gpio_mode_set, a 16-pin loop.
- Start-up, per side (init_joystock 0x08004bf4 then init_kth57xx 0x08004c84). Select the bus, wait for the 25 ms flag, then the steps of KTH57XXInitial, which are a wait for the 5 ms flag, command 0x80 and a status read, then KTH57XXRegInitial 0x08003460, which writes register 28 = 0x1444, register 30 = 0x8000 and register 29 = 0x2000 for the right sensor or 0xE000 for the left, each with command 0x60 and a status read. Then init_kth57xx waits for the 5 ms flag, sends command 0x2F, reads the status and waits for the 10 ms flag. A nonzero status counts as success, and both results are logged and stored in joystick_init_fail_left and joystick_init_fail_right, which nothing reads. In the sample driver naming 0x2F is the wake-up and sleep mode for all four axes, so the sensor converts on its own (inference, no datasheet checked).
- Per report, read_axis_data 0x08005758 reads both triggers and then calls KTH57XXDataRead_syn 0x08003256. That sends command 0x4F to both sensors in one dual-bus transaction ending with a stop (KTH57XXModeCOM_syn 0x08003328), then reads 9 bytes from both in a second one (KTH57XXReadData_syn 0x0800338c) into axis_data_left and axis_data_right, with no wait in between (the Odin 3 waits delay_us(20)). In the sample driver naming the 9 bytes are a status byte and four 16-bit words (inference).
- The stock read takes about 517 us, of which 243 us are the two gpio_mode_set calls of each SDA direction change (inference from the emulator model in mod/test/run_tests.py at the cycles per instruction that reproduce the measured stock rate).

Stick math (get_left_stick 0x08004238, get_right_stick 0x080043f0)

- The code takes bytes 3 to 8 of a sensor as three big endian words. The first is used as an angle, the other two as field components.
- The tilt is the absolute value of sin(atan(6 x field_y / (field_z - 32768))), the quotient in float and atan and sin in double.
- A response curve maps the tilt t to a radius r. 0.3 t below 0.3, (t - 0.3) x 0.7 + 0.09 below 0.8, else t - 0.8 + 0.44, so r is at most 0.64.
- The angle is word x 360 / 65535 / 180 x 3.1415925 in float, so the turn has 65535 steps.
- x = -r sin(angle) x 2400 and y = -r cos(angle) x 2400 in double, truncated to 16 bits, so an axis spans at most about plus or minus 1536.
- That is atan, sin, sin and cos in double per stick, 8 double trig calls and about 30 other soft-float calls per report.
- An axis is updated in the report only when it moved more than debounce from the last reported value, or while fewer than 200 y updates were made since boot (20 on the Odin 3).

Report building (joystick_process 0x08004fa4)

- read_key, then when debounce != 0 read_axis_data (both triggers and both sensors) and the two stick functions. Then sendCmdBuf(2, joystick_report, 14), a 23-byte frame. Then, if frame_rate >= 1, delay_ms(frame_rate).
- With debounce == 0 the triggers and sticks are not read and stay stale.
- There is no calibration path and no 26-byte report on the Thor.
- Report payload (little endian halfwords). [0..1] keys, [2..3] trigger PA6, [4..5] trigger PB0, [6..9] left x and y, [10..13] right x and y.

Android protocol (USART1)

- USART1 0x40004400 on PA2 TX and PA3 RX, 115200 baud 8N1 (BRR 625 at 72 MHz), receive interrupt. USART1_IRQHandler 0x080039cc passes each byte to McuProtocolMain 0x080034f4, so frame parsing and command handling run inside the interrupt, including the blocking debug prints of the handlers.
- Frame in both directions. A5 D3 5A 3D, sequence, command, length low, length high, payload, checksum. The checksum is the XOR of sequence, command, both length bytes and the payload.
- Receive. McuProtocolMain is a byte state machine (cmd_parse_state) that fills comm_rx. Payloads of 280 bytes or more are dropped with a log line. A checksum error logs sequence, length, command and checksum. A frame with length 0 is accepted when sequence XOR command is 0, and processCMD then passes it on with length 0, so processData acts on the first payload byte left by the previous frame (the Odin 3 only logs such a frame). The received sequence number is not checked. processCMD 0x08005220 handles only frame command 0x01 and passes the payload to processData 0x080052a0, payload[0] is the sub-command.
- Send. sendCmdBuf 0x08005920, sendCmdData0 0x08005978 and sendCmdData0Buf 0x08005994 fill the frame buffer send_frame and call write_frame 0x080060b8, which sets the sequence byte (mcu_frame_seq, 1 to 255, shared by all frames), computes the checksum and sends every byte with uart1_send_byte 0x08005edc, which polls TBE. Nothing is sent while uart_frame_mute == 1. DMA_Config prepares USART1 DMA channels 3 (transmit) and 4 (receive) and enables the USART transmit DMA request, but leaves both channels disabled, so all sending is polled by the CPU.

Sub-commands from Android (frame command 0x01, payload[0])

- 0x01. Queued, reply cmd 1 payload [01].
- 0x02. Queued, reply cmd 1 payload [02, version string] (sendCmdData0Buf, 33 characters and a 43-byte frame). The Thor answers V02.09.001.01 of 2025-09-05 with the build time after it. The 02 is the version word at 0x08002404 (get_app_version 0x0800422c).
- 0x05. set_parameter 0x08005aa4 when the payload length is not 2 to 9. payload[1] must be 1, then debounce = big endian payload[2..5], frame_rate = big endian payload[6..9], send_report_enable = 1, log both values, queued reply cmd 1 payload [05]. Other payload[1] values are logged as unknown.
- 0x06. Queued, reply cmd 1 payload [06 16].
- 0x07. mcu_work_mode = payload[1] (initial 1, 2 stops reports and sends status 7 every 500 ms), no reply.
- 0x08. processTestData 0x0800537c copies the payload into the test frame, queued reply sendUartTest 0x080059f8, which echoes the payload as cmd 1 and sends with uart1_send_byte directly, so the mute does not apply to it.
- 0x09. uart_frame_mute = payload[1] (initial 2, 1 mutes write_frame), no reply.
- 0xE9. Queued, then the upgrade path below.
- Every other sub-command is only logged as unknown. The Thor image has none of the Odin 3 calibration sub-commands 0xA0 to 0xA6.
- Replies go through the 16-entry queue send_queue and are sent from the main loop, one per pass.

Parameters from Android

- debounce is a deadband for triggers and sticks, not a key debounce. A value is reported only when it changed by more than debounce. 0 switches the analog reads off.
- frame_rate is a wait, not a rate. 0 is no wait, N >= 1 adds delay_ms(N) after each report, -1 switches to one report per 10 ms flag, <= -2 stops reports.
- Armada's rsinput driver sends debounce 6 and frame_rate = the report-period of the device tree, which is 0 on the Thor, so reports are free running.
- send_report_enable is set only by set_parameter and never cleared.

Debug console (USART0)

- USART0 0x40013800 on PB6 TX and PB7 RX, 115200 baud. printf (0x0800611c) goes through fputc 0x08004178, which writes a byte and polls TBE, so every debug print blocks the caller for its full line time (about 87 us per character). USART0_IRQHandler 0x0800397c would echo received bytes masked to 7 bits.
- Log lines start with the function name and the source line. The image holds about 20 debug texts. The version line at start, the 1 s status line, the result of each sensor start-up, an I2C acknowledge error, an unknown ADC channel, the protocol errors (checksum, length, unknown command and sub-command), the set_parameter values, a too long send, the update request and the reset notice.

Flash and the upgrade path

- Sub-command 0xE9 is queued. processWaitingData logs the request and calls drv_system_upgrade 0x0800409c, which erases the page at 0x08002400 with flash_erase 0x080040b0 (GD32E23x library fmc_unlock 0x08004158, fmc_flag_clear 0x080040d4 of END, WPERR and PGERR, fmc_page_erase 0x080040ec, fmc_flag_clear, fmc_lock 0x080040dc). Then drv_system_reset 0x08004054 logs the reset and resets through AIRCR (nvic_system_reset 0x080051ec).
- The bootloader then finds no valid application marker and stays resident for the update. On the Thor it answered with 0xEA and later its version (docs/recovery.md).
- The application never writes flash itself and has no other path into the bootloader.

Report timing

- No timer gates the reports with frame_rate 0. The report period is the length of one main loop pass.
- One pass is read_key (16 gpio_input_bit_get calls), two get_adc_value calls, the dual-bus sensor read, the stick math, a 23-byte frame sent by polling, waiting_queue_process and three Timer_GetFlag calls.
- The 23-byte frame takes 23 x 10 / 115200 = 2.0 ms of line time. write_frame returns once the last byte is in the data register, so the CPU waits about 1.8 ms per report.
- The emulator model in mod/test/run_tests.py counts 51040 to 92254 instructions per stock report, about three quarters of them in the stick math and about 20000 in the sensor read. 1.91 cycles per instruction with about 20 percent interrupt load reproduce the measured rate (inference).
- Interrupt load. TIMER2 at 90.9 kHz, the ADC interrupt at about 18 kHz and SysTick at 10 kHz, all at the same priority (inference for the ADC rate).
- Measured on the Thor (docs/device-tests/2026-12-20-thor-stock-report-rate.md). 214, 215 and 215 reports/s from the report_rate attribute, 216 reports/s in the probe of the update interface, and 1074 to 1075 host UART interrupts per 5 s, about one per report. That is about 4.6 ms per report.
- Once per second the 1000 ms debug line (about 30 characters, about 2.6 ms) is printed by polling in the main loop, so one report gap per second is longer (inference from the code path, not measured).
- A key press is sampled at the start of a pass and sent at its end, so the MCU adds between about 4.6 ms and two passes, about 9 ms, from the press to the last byte of the frame (inference).
- Stick values are read once per pass, about 2 ms before the frame starts (inference).

Ways to faster reports

The changes in mod/ follow from the points above, each measured on the Thor (docs/device-tests/2026-12-20-thor-flash-steps.md).

- Send the report by DMA (the channels are already prepared by DMA_Config), 253 to 256 reports/s at 115200.
- Raise the USART1 baud rate on both sides, 335 to 336 reports/s at 1000000 baud.
- Compute the stick values in fixed point with the stock results, 945 to 946 reports/s at 1000000 baud. The bit-banged sensor read is then the largest part of a report.
