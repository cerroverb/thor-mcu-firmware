Thor (stock 09.001.01), 2026-12-20, ac6/6.18: 67 of 67 drivers ledger functions MATCH. New lines: rcu_adc_clock_config 08005520, timer_enable 08005c90, usart_enable 08005fac (library sources unchanged). write_frame MATCH with mcu_frame_seq at 0x20000720. transform_stick_data has no Thor counterpart (no calibration report). USART0 and USART1 115200 baud and TIMER2 prescaler 71 / period 10 are unchanged from the Odin 3 (same sources match). The notes below use Odin 3 addresses.

Drivers group notes (2026-12-19)

The driver layer is the GigaDevice GD32E23x standard peripheral library V1.0.0 (2019-02-19). The library files are verbatim copies (BSD-3-Clause, license header kept) from https://github.com/KemGong/GD32_TIMER2_PWM_DMA/tree/HEAD/Firmware/GD32E23x_standard_peripheral. The official repository https://github.com/GigaDevice-GD32-MCU/GD32E23x_Firmware_Library only has V2.5.0. V1.1.0 does not fit: rcu_clock_freq_get in the image computes the ADC clock as ahb/(adcps+1) or apb2/adcps, which is the V1.0.0 code. gd32e23x.h here is a reduced copy of the library header (no CMSIS includes) with HXTAL_VALUE 12000000, the crystal value in rcu_clock_freq_get. The vendor code is in the form of the GD32E23x examples (rcu_config, dma_config, adc_config, timer_config, fputc).

Build flags. Matching needs -fshort-enums -fshort-wchar besides -Os (the Keil uVision default "Short enums/wchar"). Without them usart_flag_get and usart_interrupt_enable keep the & 0xFFFF of USART_REG_VAL, and several pools differ. The flash_erase.c and i2c_kth ledgers give the same results with and without these two flags.

Compiler. The 8 remaining DIFFs are not source problems as far as analysis shows. The library C is verbatim, and every DIFF is a code generation choice. Arm Compiler 6.24 and 6.23 sink identical code at the end of switch arms into one shared tail (SimplifyCFG sinking), and the image never does. With -mllvm -simplifycfg-sink-common=false (rejected by the checker), transform_stick_data, adc_channel_length_config and adc_regular_channel_config come out identical apart from pool offsets. The image also has no jump table for a 3-case switch (rcu_clock_freq_get), a word jump table where 6.24 makes a byte table (rcu_adc_clock_config), constants built again in each branch (adc_special_function_config), and add where 6.24 uses orr for an address (timer_init). Inference: the firmware was built with an older armclang than 6.23, which is not under /var/opt/odin3-mcu-matchcheck/toolchain. adc_channel_length_config matches with 6.24 at -O1, the only one that matches at another level. Mixing levels within one file is not plausible, so the ledger keeps -Os.

Symbols. __aeabi_memclr4 is the same microlib entry as __aeabi_memclr (memseta.o: memclr, memclr4 and memclr8 all at offset 0xf), so dma_struct_para_init calls 0x0800292e. src/main/symbols.txt has 08004061 dma_channel_enable. That address is dma_channel_disable (bics), and dma_channel_enable is 08004071. The drivers ledger was checked with that line removed from the merged symbols file. src/symbols.txt rcu_set (0x08005c94) is rcu_periph_clock_enable.

Hardware facts (from code; frequencies are inference because SystemInit is in another group)
- USART0 (0x40013800, debug, printf through fputc): PB6 TX, PB7 RX, AF0, 115200 baud (usart_baudrate_set(USART0, 0xe1 << 9)), RBNE interrupt.
- USART1 (0x40004400, Android link, vector USART1_IRQHandler): PA2 TX, PA3 RX, AF1, 115200 baud 8N1, RBNE interrupt (IRQ 28). DMA channel 3/4 interrupt (IRQ 11) enabled, then DMA_Config (main group, USART1 DMA setup).
- 115200 baud 8N1 is 11520 bytes/s. At 344 reports/s (armada#808) that is at most 33 bytes per report, so the UART speed alone can limit the report rate once frames get longer. Raising the rate may need a higher baud on both sides.
- TIMER2 (0x40000400): prescaler 71, period 10, update interrupt (IRQ 16). TIMER2_IRQHandler (0x08003900) clears the flag, calls adc_software_trigger_enable(ADC_REGULAR_CHANNEL) and counts timer2_update_count. At an assumed 72 MHz timer clock (12 MHz HXTAL x 6) that is a conversion trigger every 11 us (90.9 kHz). TIMER2 starts the stick ADC only. It does not set the report cadence. The report cadence comes from the main loop and the SysTick counters behind Timer_GetFlag (main group).
- ADC: PA6 (channel 6) and PB0 (channel 8), scan mode, 7.5-cycle sampling, 16x oversampling with a 4-bit shift, clock APB2/6. DMA channel 0 stores the results in circular mode into data_adc_dma_buffer[2] (16-bit, priority high). EOC interrupt (IRQ 12). adc_init waits for Timer_GetFlag(8) at the end.
- write_frame (0x080067dc) puts a sequence number 1..255 (mcu_frame_seq) at frame[4], XORs frame[4 .. 8+len16(frame[6..7])-1] into frame[checksum_index], and sends frame[0..checksum_index] byte by byte with polling (uart1_send_byte waits on TBE). It sends nothing while uart_frame_mute == 1. Sending is blocking, so each report costs its full UART time in the main loop.
- transform_stick_data (0x080063c0): stick axis = ((hi << 8) + lo - 1024) * 6.8f, converted to int, from the KTH577X bytes at axis_data_left (left) and axis_data_right (right). The three raw words are copied from axis_raw_left / axis_raw_right.

Functions (address, name, what it does, result with ac6/6.24 -Os -fshort-enums -fshort-wchar)
08003a94 USART2_gpio_config (name inferred; must sort between USART1_IRQHandler and adc_*) PA2/PA3 AF1 pins and the DMA clock, MATCH (110, then a 2-byte pad)
08003b04 adc_calibration_enable, MATCH
08003b24 adc_channel_length_config, DIFF (switch tail sinking; MATCH at -O1)
08003b64 adc_config, MATCH
08003be4 adc_data_alignment_config, MATCH
08003bfc adc_dma_mode_enable, MATCH
08003c0c adc_enable, MATCH
08003c20 adc_external_trigger_config, MATCH
08003c60 adc_external_trigger_source_config, MATCH
08003c88 adc_init (name inferred) rcu_config, analog pins, dma_config, adc_config, timer_config, wait flag 8, MATCH
08003cc8 adc_interrupt_enable, MATCH
08003cf0 adc_interrupt_flag_clear, MATCH
08003d00 adc_oversample_mode_config, MATCH
08003d2c adc_oversample_mode_enable, MATCH
08003d3c adc_regular_channel_config, DIFF (tail sinking: 128 bytes against 140)
08003dc8 adc_software_trigger_enable, MATCH
08003dec adc_special_function_config, DIFF (constant materialisation: 88 against 92)
08004060 dma_channel_disable, MATCH
08004070 dma_channel_enable, MATCH
08004080 dma_circulation_disable, MATCH
08004090 dma_circulation_enable, MATCH
080040a0 dma_config, MATCH
08004104 dma_deinit, MATCH
08004134 dma_init, MATCH
080041a4 dma_memory_to_memory_disable, MATCH
080041bc dma_struct_para_init, MATCH (10, then a 2-byte pad)
080042ec fputc, MATCH
08005a9c rcu_adc_clock_config, DIFF (188 against 164). Before arm-cp-islands our MIR is the firmware sequence (lsls r0,r0,#2; adr r3; ldr r0,[r3,r0]; mov pc,r0), and 6.21 to 6.24 then compress it to a byte table. The image keeps the word table, so the vendor compiler did not compress when the shifted index reuses the index register. Inference: an armclang older than 6.21. Not reachable from source without changing the library.
08005b58 rcu_clock_freq_get, DIFF under 6.21 to 6.24 (280). The rest is identical; only the ldrb of ahb_exp is scheduled before the second and third RCU_CFG0 volatile loads (image: after them and sunk past cmp clock,#5). Reordering the three GET_BITS reads (hand edit, tried and dropped) does not change it.
08005c70 rcu_config, MATCH
08005c94 rcu_periph_clock_enable, MATCH
08005ca8 rcu_periph_reset_disable, MATCH
08005cbc rcu_periph_reset_enable, MATCH
08006208 timer_config, MATCH
08006260 timer_deinit, MATCH
080062d0 timer_enable, MATCH
080062da timer_flag_clear, MATCH (8; timer_interrupt_flag_clear gives the same code but sorts after timer_init)
080062e4 timer_init, MATCH with ac6/6.22 on the verbatim V1.0.0 source (6.21, 6.23, 6.24 expand the rotate into lsrs/lsls/adds; the image and 6.22 keep rors). Ledger line uses ac6/6.22; all of gd32e23x_timer.c matches with 6.22.
08006390 timer_interrupt_enable, MATCH
08006398 timer_interrupt_flag_get, MATCH
080063ac timer_struct_para_init, MATCH
080063c0 transform_stick_data (name inferred) raw stick bytes to the stick record, DIFF (tail sinking merges the two sides: 172 against 228)
080064a4 uart0_config (name inferred), MATCH
080064f8 uart0_gpio_config (name inferred), MATCH
08006570 uart1_config (name inferred), MATCH
08006600 uart1_send_byte (name inferred), MATCH
08006624 usart_baudrate_set, MATCH
08006678 usart_data_receive, MATCH
08006680 usart_data_transmit, MATCH
0800668c usart_deinit, MATCH
080066c0 usart_dma_transmit_config, MATCH
080066d0 usart_enable, MATCH
080066da usart_flag_clear, MATCH
080066ea usart_flag_get, MATCH
080066fa usart_interrupt_enable, MATCH
0800670c usart_interrupt_flag_clear, MATCH
08006734 usart_overrun_disable, MATCH
08006746 usart_parity_config, MATCH
08006760 usart_receive_config, MATCH
08006770 usart_stop_bit_set, MATCH
0800678a usart_transmit_config, MATCH
0800679a usart_word_length_set, MATCH (24, then a 2-byte pad)
080067b4 waiting_queue_process (name inferred; must sort after usart_word_length_set) passes one queued link byte (send_queue, 16 entries) to processWaitingData, MATCH
080067dc write_frame (name inferred) frame sequence, XOR checksum and blocking send on USART1, MATCH with ac6/6.18 (with and without -g; see Round 7)

Library versions checked in round 2 (2026-12-19) for rcu_adc_clock_config, rcu_clock_freq_get and timer_init, comparing the function bodies with whitespace removed:
- V1.0.0: KemGong/GD32_TIMER2_PWM_DMA (in use), xjtuecho/BluePill, RoboDurden/Hoverboard-Firmware-Hack-Gen2.x-GD32, wuzhl2018/TencentOS-tiny. Identical.
- V1.0.0 header but V1.1.0 rcu_clock_freq_get (switch(adcps)): CommunityGD32Cores/gigadevice-firmware-and-docs GD32E23x_Demo_Suites_V1.0.1, am32-firmware/AM32, CommunityGD32Cores/ArduinoCore-GD32; V1.1.1 and V1.1.2 in gigadevice-firmware-and-docs. Same switch(adcps) form, which the image does not have.
- V1.0.1: RT-Thread-packages/gd32-arm-series. V2.3.0: GD32-MCU-IOT/hal_gigadevice_zephyr. V2.5.0: sergz72/ARM. rcu_clock_freq_get has the switch(adcps) form; the other two functions differ from V1.0.0 only in whitespace.
Result: no other version matches better; V1.0.0 stays, verbatim. rcu_adc_clock_config and timer_init are the same text in every version, so their DIFFs are compiler differences.
- Round 2: write_frame best DIFF at +0x28. The firmware peels the first checksum byte (checksum = seq), now written explicitly. The send loop matches with an int counter and the bound (uint16_t)(checksum_index + 1). Left: the firmware tests end == 5 with the flags of the earlier cmp end, #5 and computes end - 5 after it, ours folds that test into subs end, #5 (registers differ from there to the loop). No source form found among about 20 tried.

Round 5 (2026-12-19), CMSIS core headers
- Fetched core_cm23.h, core_cm0.h, core_cm0plus.h, cmsis_armclang.h, cmsis_armclang_ltm.h, cmsis_compiler.h, cmsis_version.h, mpu_armv8.h for every tag 5.0.0 to 5.9.0 (and 5.0.0-Beta4) of https://github.com/ARM-software/CMSIS_5 (CMSIS/Core/Include, Apache-2.0) into work/cmsis/TAG, and the verbatim GD32E23x V1.0.0 headers and library sources of https://github.com/KemGong/GD32_TIMER2_PWM_DMA (Firmware/CMSIS/GD/GD32E23x, Firmware/GD32E23x_standard_peripheral, Project/gd32e23x_libopt.h) into work/gd32. GigaDevice bundles core_cm23.h V5.0.1 (25 Nov 2016) in https://github.com/GigaDevice-GD32-MCU/GD32E23x_Firmware_Library (Firmware/CMSIS).
- Verbatim headers cannot pass the checker. cmsis_armclang.h holds __ASM functions in every release, and from 5.6.0 on __NVIC_EnableIRQ itself holds __COMPILER_BARRIER (an __ASM memory clobber). Test method in work/cmsis-test. A wrapper per library file (#define GD32E230, HXTAL_VALUE 12000000, #include the verbatim file), armclang -E against one release, strip.py removes the top-level declarations that hold asm (unused static inline functions, no code), root checker on the result.
- Result for all 60 library functions of the ledgers (adc, dma, gpio, rcu, timer, usart, misc, SystemInit). 55 of 60 MATCH for 5.0.0 to 5.5.1 (identical verdicts), 54 of 60 for 5.6.0 to 5.9.0 (the strip removes the barrier-holding EnableIRQ, so misc.c does not compile). DIFF in every release are rcu_adc_clock_config, rcu_clock_freq_get (no CMSIS code in them), nvic_irq_enable, nvic_vector_table_set (20 against 24) and verbatim SystemInit (236 against 240). Unstripped 5.9.0 compiled directly gives the same nvic_irq_enable code apart from the empty asm. No release changes a verdict, so the tree keeps the reduced headers.
- The verbatim GD32E23x gd32e23x_gpio.c also matches the 6 gpio functions of src/i2c_kth/gpio.c.

Round 6 (2026-12-19, ac6/6.18)
- write_frame best DIFF 6 words (was 13). Plain form now: checksum = 0; for (i = 4; i < end; i++) checksum ^= frame[i]; with int checksum and an unsigned int send counter. The IR has the image's shape (peeled seq byte, end < 5 and end == 5 tests), the send loop matches. Left: the trip count end - 5 is computed before the end == 5 branch and folds the second compare into subs, the image keeps one cmp end, #5 for both branches and subtracts in the loop preheader. Not changed by statement order, declaration scope, -g, index, end and checksum types (about 230 forms) or an inlined helper.
- rcu_clock_freq_get: the code is identical under 6.18 (also byte-identical in the full link, build/RESULT.md). The checker only reports "+0x10c: +0x0 is data of unknown length". That word is the address of apb2_exp, which armclang emits as a private constant in .rodata.cst8 without an object symbol, so the checker cannot compare its bytes. The firmware word 0x08006d9e points at 00 00 00 00 01 02 03 04, the table. Making apb1_exp and apb2_exp static gives MATCH, but changes the verbatim library text, so the file stays verbatim.
- rcu_adc_clock_config: with -g added to the flags, 6.18 produces the image's word jump table (lsls, adr, ldr, mov pc) and all code bytes are equal. Without -g it builds the byte table (164 bytes). Inference: debug info puts a DBG_VALUE between the shift and the adr, so arm-cp-islands no longer recognises the table sequence and does not compress it; Keil projects build with debug info by default. The checker still says DIFF with -g, because the ten table words are relocations into the function's own .text ("is not read-only data"). Checked by hand: the addends are 0x4d 0x57 0x69 0x6d 0x71 0x77 0x7d 0x89 0xa7 0x95, the same offsets the firmware table holds from 0x08005a9c. All other ledger functions give the same verdict with -g (every MATCH stays), so -g is likely part of the original flags. The ledgers are not switched; that decision is open.
- The Windows builds under toolchain/ac6w (6.16, 6.18, 6.19) do not run on an aarch64 Linux host (wibo is x86-64: "Failed to resolve imports for main module").

Round 7 (2026-12-19, ac6/6.18 -g)
- write_frame MATCH. Cause of the old DIFF: CodeGenPrepare optimizeBranch rewrites `br (icmp eq end, 5)` with `end - 5` (the LSR trip count) in the successor into `icmp eq (end - 5), 0`, which moves the subtraction before the beq and folds it into subs. -mllvm -disable-cgp gave the firmware code, so the source has to give the compare and the trip count different IR values. Reading the length as one unaligned 16-bit field (packed struct frame_head, header/seq/cmd/length as in protocol.h struct uart_frame) does that: the i16 load is expanded to the same two ldrb, the compare and the subtraction no longer share one IR value (inference from the IR change; the code was checked, the pass detail of the uxth merge was not). Byte reads combined in C (all earlier forms) always fold. Also MATCH without -g; DIFF with 6.21 (pool order).

FMC (2026-12-19, final cleanup). gd32e23x_fmc.c and gd32e23x_fmc.h are verbatim copies of the same library V1.0.0 (https://github.com/KemGong/GD32_TIMER2_PWM_DMA, Firmware/GD32E23x_standard_peripheral/Source/gd32e23x_fmc.c and Include/gd32e23x_fmc.h, sha256 f8f4684f... and 31e52a17...). They replace the hand-written src/flash.c (flash_unlock, flash_lock, flash_flag_clear, flash_page_erase). With 6.18 and the established flags fmc_flag_clear, fmc_lock, fmc_page_erase and fmc_unlock compile to the same bytes, and their names keep the image order: flash_erase < fmc_flag_clear < fmc_lock < fmc_page_erase < fmc_unlock < fputc, the same slots 0x08004248 to 0x080042cc. clang inlines fmc_ready_wait and fmc_state_get into fmc_page_erase, and armlink removes them and every other unused fmc_* and ob_* function, so the image keeps exactly four FMC functions. All four MATCH (drivers ledger), and build/link.sh stays byte-identical. flash_erase (src/flash_erase.c) stays application code and calls the library.
