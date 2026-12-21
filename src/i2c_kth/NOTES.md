Group i2c_kth (Thor): KTH57XX Hall stick sensors, GPIO driver, bit-banged I2C, delays, ADC averages.

Ledger result (2026-12-20): 46 of 46 functions of src/i2c_kth/ledger.tsv match, all on ac6/6.18.

Files used by the Thor ledger
- ../drivers/gd32e23x_gpio.c: the six gpio_* functions (verbatim GigaDevice GD32E23x V1.0.0 library).
- iic_pins.c: pin operations called through function pointers, plus the two bus structs (RW data).
- iic.c, iic.h: bit-banged I2C core, single bus (through kth57cc_iic_current) and _dual (both buses in step). iic.h holds the prototypes so kth57xx.c can avoid odin3_mcu.h (its axis_data_left/right are the Odin 3 5-byte arrays, the Thor ones have 9 bytes).
- delay.c: delay_ms, delay_us. data.c: data_filter_adc0/1 (data_acquire and data_set_mode in it are Odin 3 only).
- kth57xx.c: the older KTH57XX driver (names from the Conntek sample driver, see docs/prior-work.md; nothing copied). sensor_sample.c: func_08005758.
- kth577x.c, kth577x_measure.c, restore.c: Odin 3 KTH577X code, not in the Thor image; kept for reference, not in the ledger.

Functions (address, name, what, status)
- 08002a48: not app code. Microlib mf_p.l dadd.o (__aeabi_dadd 0x08002a48, __aeabi_dsub 0x08002b90, __aeabi_drsub 0x08002b9c, 356 bytes); identical to the key except the 6 relocated BL sites. No source needed.
- 08003256 KTH57XXDataRead_syn (name inferred from the sample driver's KTH57XXDataRead): command 0x4f (DATA_READ, axes ZYXT) to both sensors, then KTH57XXReadData_syn(9), returns 9. MATCH
- 08003274 KTH57XXInitial(A1, A0, right): waits for time flag 0x02, chip_addr = (0x68 | A1<<1 | A0) << 1, idle command 0x80 and status read (inlined KTH57XXIdle), KTH57XXRegInitial(right). MATCH
- 080032bc KTH57XXModeCOM(com, num): single bus, address then num command bytes, no stop on success; logs lines 227/234. MATCH
- 08003328 KTH57XXModeCOM_syn(com, num): same on both buses, ends with stop; logs lines 250/257. MATCH
- 0800338c KTH57XXReadData_syn(num): address|1 on both buses, num bytes into axis_data_left/axis_data_right (0x20000070/0x20000079, 9 bytes each), nack on the last; logs line 325. MATCH (the i == num - 1 test makes clang use precomputed &x[num-1] pointers, as in the key)
- 0800342c KTH57XXReadSta(sta): single bus, reads one status byte, returns 1 on no ack. MATCH
- 08003460 KTH57XXRegInitial(right): writes reg 28 = 0x1444, reg 30 = 0x8000, reg 29 = 0x2000 (right) or 0xe000 (left), each followed by a status read. MATCH only with sta declared in RegInitial and passed by pointer to the inlined KTH57XXWriteRegister (a local sta in the helper gives a smaller frame). Ledger size 146 (code; the extent 148 includes the pad).
- 08003da8 data_filter_adc0, 08003e18 data_filter_adc1: Odin 3 source unchanged. MATCH
- 08003e88 delay_ms, 08003eb8 delay_us: Odin 3 source unchanged. MATCH
- 080045f4..0800469a gpio_af_set, gpio_bit_reset, gpio_bit_set, gpio_input_bit_get, gpio_mode_set, gpio_output_options_set. MATCH
- 080046d2..08004798 iic00_* / iic01_* (14 functions, 14 or 18 bytes). Bus 00 PA0 SCL, PA1 SDA; bus 01 PA4 SCL, PA5 SDA. All MATCH
- 080047a8 iic_ack_dual, 080047e4 iic_bus_select, 080047f8 iic_nack, 0800482c iic_nack_dual, 08004870 iic_read_byte, 080048ac iic_read_byte_dual, 08004914 iic_send_byte, 0800495c iic_send_byte_dual, 080049c4 iic_start, 08004a18 iic_start_dual, 08004a7c iic_stop, 08004ad0 iic_stop_dual, 08004b40 iic_wait_ack, 08004b84 iic_wait_ack_dual. All MATCH. iic_ack (single) is not in the image. Thor differences from the Odin 3: one delay per clock pulse (nack_dual, send_byte*: no delay before SCL high, one after; read_byte*: no delay after the bit, read_byte_dual has no delay at all), no delay before the ack wait loops, and wait_ack_dual sets up bus 1 (sda_in, scl_high) only after bus 0 acked.
- 08005758 func_08005758 (name unknown, sorts between rcu_periph_reset_enable and read_key): trigger[0] = get_adc_value(6), trigger[1] = get_adc_value(8), KTH57XXDataRead_syn(). MATCH

RAM: kth57cc_iic_00_left 0x20000010, kth57cc_iic_01_right 0x20000038, kth57cc_iic_current 0x20000060, axis_data_left 0x20000070, axis_data_right 0x20000079, chip_addr 0x20000082, delay_us_counter 0x200006f0, data_filter_adc0_* 0x200002cc.., data_filter_adc1_* 0x200004dc...

Report path facts
- Bus timing: iic_bus_t.delay is 1 on both buses (RW data init at 0x0800737c and 0x080073a4), against 8 on the Odin 3. Every wait is delay_us(1).
- Sensor I2C address byte 0xD0 (7-bit 0x68, A1 = A0 = 0), computed in KTH57XXInitial.
- init_kth57xx (08004c84, defined in kth57xx.c, see main/NOTES.md) sends command 0x2f (wake-up and sleep mode, axes ZYXT) after KTH57XXInitial, so the sensor converts on its own; each stick sample (func_08005758 -> KTH57XXDataRead_syn) is a write of command 0x4f with stop, then a 9-byte read (status, T, X, Y, Z) on both buses in step, with no wait between them (the Odin 3 waits delay_us(20)). Inference: a read returns the latest automatic conversion; its rate is set by sensor registers 28 to 30, meaning not verified against a datasheet.
- Triggers are read in the same function from ADC channels 6 and 8 (get_adc_value, the 128-sample averages of data_filter_adc0/1).
