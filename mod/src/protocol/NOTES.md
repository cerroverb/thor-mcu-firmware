protocol group notes, Thor (2026-12-20, ac6/6.18)

Method and file grouping as in the Odin 3 decompile's src/protocol/NOTES.md (one protocol.c for the string pool order, variadic set_parameter, word array comm_rx.test). Thor differences from the Odin 3 source: __LINE__ values, no length-0 check in processCMD, no calibration sub-commands (0xA0 to 0xA6) in processData, no hex dump after a checksum error in McuProtocolMain, frame_rate initialised to -1.

Functions (address, name, purpose, status)
- 080034f4 McuProtocolMain(byte): USART1 receive state machine (A5 D3 5A 3D, seq, cmd, len low, len high, payload, xor); lines 455, 461, 482, 490. MATCH.
- 0800371c SysTick_Handler: 100 us tick counter mcu_ticks (wrap 60000), every 10th tick mcu_time_ms++ and tick_ms_pending++. Source systick_handler.c (copy of the Odin 3 main group file, taken here by agreement). MATCH.
- 0800397c USART0_IRQHandler: debug console echo (rx_debug_byte 0x2000075d). MATCH.
- 080039cc USART1_IRQHandler: RXNE byte to McuProtocolMain. MATCH.
- 08005220 processCMD(data, len): cmd 0x01 to processData, else log line 384. MATCH.
- 080052a0 processData(data, len): sub-commands 0x01, 0x02, 0x05, 0x06, 0x07, 0x08, 0x09, 0xE9; default line 362. MATCH.
- 0800537c processTestData(): lines 303, 310. MATCH.
- 0800542c processWaitingData(cmd): lines 36, 49. MATCH.
- 08005920 sendCmdBuf(cmd, buf, len): len < 56, line 190. MATCH.
- 08005978 sendCmdData0(cmd, data0). MATCH (address confirmed, a separate function between sendCmdBuf and sendCmdData0Buf).
- 08005994 sendCmdData0Buf(cmd, data0, buf, len): line 169. MATCH.
- 080059f8 sendUartTest(): line 211. MATCH.
- 08005aa4 set_parameter(data, ...): data[0] == 1 sets send_report_enable, debounce = BE32(data[1..4]), frame_rate = BE32(data[5..8]), queues 0x05; lines 289, 294. MATCH.
- 08005b7c systick_init: SysTick at SystemCoreClock / 10000 (72 MHz, 10 kHz). MATCH.

Thor RAM addresses (src/protocol/symbols.txt): frame_rate 0x2000000c (.data, initial -1), mcu_work_mode 0x20000064 (1), uart_frame_mute 0x20000065 (2), cmd_parse_state 0x20000083, comm_rx 0x20000088, debounce 0x200006ec, send_frame 0x20000760, send_report_enable 0x200007b2, mcu_ticks 0x20000754, mcu_time_ms 0x20000758, mcu_time_subticks 0x2000075c. data_cal_active stays defined in protocol.c although no Thor protocol function uses it; its Thor address is unknown.

Report path (read from the key, functions outside this group)
- uart0_config (0x08005d80) and uart1_config (0x08005e4c) both pass 0xE1 << 9 = 115200 to usart_baudrate_set. USART1 carries the Android link.
- write_frame (0x080060b8): nothing when uart_frame_mute == 1; seq counter 1..255 (0x20000720); xor; blocking byte writes.
- joystick_process (0x08004fa4): returns while send_report_enable == 0 or mcu_work_mode == 2; reads keys (0x08005774); only when debounce != 0 also 0x08005758 and the two stick reads (0x08004238, 0x080043f0) into report +6..+12; always sendCmdBuf(0x02, 0x20000710, 14), a 23-byte frame (no 26-byte calibration report); then delay_ms(frame_rate) when frame_rate >= 1.
- Inference: 23 bytes at 115200 8N1 block about 2.0 ms, so about 500 reports/s at most at this baud rate.
