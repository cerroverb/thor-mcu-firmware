The modified Thor controller firmware, built from a matching decompile of the stock application with compile-time switches. The decompiled stock source is AYN's code and is not part of this repository. Only the new code is here (src/recovery, src/link, src/stick, src/include/mod_config.h), together with the build script, the tests and the checks. The stock files the changes touch exist only in the decompiled tree, and the deltas in ../patcher carry the result.

With the decompiled tree in place, build.sh builds every image, checks each with tools/check_image.py and fails unless the build with all switches off is byte-identical to the stock file. The tests run in the Unicorn emulator (python-unicorn). stick_verify.py also needs AYNThorOS/thor-gamepad-mcu at 8b3df3f in ../upstream/thor-gamepad-mcu and test/stick_probe.c from the decompiled tree.

```
echo "=== build ==="
mod/build.sh
echo "=== emulator tests ==="
cd mod && python3 -I test/run_tests.py && python3 -I test/stick_verify.py 1000000
```

The images, steps 1 to 4 of the tests on the Thor (../docs/device-tests/2026-12-20-thor-flash-steps.md).

- out/thor-mod-recovery.bin, change 1, 20608 bytes, sha256 3706b216499d1d12c3ae80f418c99530daaebf54282df1f25600fa74f55660f9
- out/thor-mod-recovery-txdma.bin, changes 1 and 2, 20728 bytes, sha256 60654d68769c58216e4eab6196a93172fc0439231ffd0f869ff41e36572b5b12
- out/thor-mod-recovery-txdma-link.bin, changes 1 to 3, 21464 bytes, sha256 4d081cb5b147a1b85cae6b0248488124fed474730cd999d1072703c48cfd0698
- out/thor-mod-recovery-txdma-link-stick.bin, changes 1 to 3 and 7, 22432 bytes, sha256 63340b66506ff7e08713211fca2a1b2a584b6ad99a2237111457c61d20aceba3, the recommended image. Step 4b on the Thor (acea7f5e0d48697a9127ca703614aa468c5a9d20483fc47bd7a5744acc40e929) had the same change 7 with the 64-bit multiply and memcmp of Arm's microlib. Change 7 does both itself, so the delta holds no microlib code, and its outputs are identical to stock on all 2185029 test inputs. On the Thor this image gives 945 to 946 reports/s over two minutes (step 4b 969 to 971), boot_failures 0.

The step 3 image flashed on the Thor (sha256 c722c8a4ac3600ca85fbcb964a09b68bdca85f06223dc5e87ec6989d7c6fc235, 21440 bytes) was built before the quiet switch of change 3. The patcher delta without fast stick math reproduces that flashed image. The step 3 image build.sh gives now is the same plus the quiet switch, which was tested on the Thor only as part of step 4b.

The switches are in src/include/mod_config.h (MOD_RECOVERY, MOD_TX_DMA, MOD_TX_LEAD_BYTES, MOD_LINK_SPEED, MOD_STICK_FAST). Every image keeps the stock initial SP 0x20001000, build.sh shrinks the stack by what the changes add to RAM (2024, 1984, 1960 and 1936 bytes instead of 2048). check_image.py fails the build unless the image fits the 22 KB application area, keeps the stock initial SP and vector layout and links no RAM above the initial SP.

Change 1 is the recovery layer (MOD_RECOVERY, src/recovery), ported from AYNThorOS/thor-gamepad-mcu at 8b3df3f (BSD-3-Clause, src/recovery/LICENSE-ThorOS) through the Odin 3 mod (cerroverb/odin3-controller-mod). Before SystemInit the reset path reads and clears the reset flags, updates a boot record and starts the watchdog (FWDGT, 1 s). Sub-command 0xE9 is decoded in the USART1 interrupt, erases the bootloader info page and resets, so the stock bootloader stays reachable even when the main loop hangs. HardFault and unexpected interrupts record PC and LR and reset. The 6th failed boot in a row erases the info page before anything else runs. Bytes without any valid frame in the first 30 s also enter the bootloader. Sub-command 0xF0 answers with boot_count, boot_failures, the reset flags and the last fault. The boot record lies at 0x20001000, the address ThorOS uses on the Thor above the 4 KB the bootloader zero-fills. Step 1 on the Thor showed that it survives a reflash.

Change 2 sends report frames by DMA (MOD_TX_DMA). write_frame hands a finished frame to DMA channel 3, joystick_process starts the stick read while the last 8 bytes of the previous frame are on the line and reads the keys right before the send. Same wire format, same 115200.

Change 3 is the link speed switch (MOD_LINK_SPEED, src/link), ported from the same ThorOS commit (baud_poll, link_set_baud, the SET_BAUD sequence). The image starts at 115200 like stock. Sub-command 0xF1 with the rate as u32 little endian is answered at the old rate, then the MCU switches. Any valid frame at the new rate within 200 ms keeps it, otherwise it goes back to 115200, and so it does after 4 line errors without a valid frame. Rates are 115200, 230400, 460800, 921600 and 1000000. The stock firmware logs set_parameter from inside the USART1 interrupt, which overwrote the request on the Odin 3, so no log runs inside an interrupt. While a switch waits for the host's first frame at the new rate no report is sent, because the Thor's host UART hands a reply over only after an idle gap. The host side is patch 1326 of cerroverb/armada-rsinput (link_baud).

Change 7 is the stick math (MOD_STICK_FAST, src/stick). The stock firmware computes atan, sin, sin and cos in double precision per stick and report, about three quarters of the instructions of a stock report. stick_position reuses the last result when the six sensor bytes did not change, which is identical by construction. Otherwise it computes the tilt as 6 field_y / sqrt(offset^2 + 36 field_y^2), which is sin(atan(6 field_y / offset)) as in ThorOS stickmath.c, with the stock response curve, and the angle at the stock scale from a quarter-wave table with Taylor terms, all in fixed point. The result is used only when every value within the error bound truncates to the same int16, otherwise and for field_z 32768 the stock code runs.

The bound is BOUND_RADIUS_Q30 + r BOUND_ANGLE_Q30 in Q30 counts.

- Angle, by enumeration of all 65536 angles against the stock expression and microlib sin and cos, largest difference 6.550e-7. BOUND_ANGLE_Q30 1700000 covers 2400 times that.
- Fixed-point radius, by enumeration of all 2^32 field pairs against the exact curve, at most 1.36 / 2^30.
- Stock radius, by analysis. Two float roundings of the atan argument move sin(atan(x)) by at most 0.3849 times 2^-23, the float tilt and the float r add half an ulp each, microlib atan and sin are assumed below 1e-12. This assumes that microlib float division, multiplication and double to float conversion round to nearest, which is tested on 300000 samples and not proven.
- The floors and roundings of the products add 2400 and 2. BOUND_RADIUS_Q30 290000 covers the 279910 these give.

stick_verify.py checks the bounds in the source against what it measures and compares the stick image with the stock get_left_stick on 2185029 inputs (edge cases, a grid, every angle, every field_y, random samples), 0 differences. The fixed-point result is refused on 0.49 % of random inputs and the stock code runs.

run_tests.py (449 checks) covers the unit tests of the decoder and the boot record, the reset path, 0xE9 byte by byte, escalation across emulated resets with the first 4 KB zeroed, the watchdog feed, the receive timeout, the 0xF0 reply, DMA frames against the polled stock frames, every link speed case including the request right behind set_parameter in a real-time model of USART1, the quiet switch, the same report frame and sensor transactions in every image, the stock bus phases of the stick read and a report rate estimate calibrated on the measured stock rate. It needs the decompiled tree, because it runs the built images with their maps.

The emulator rate model rests on one measured Thor rate. Change 7 rests on the microlib rounding assumption above and on Unicorn running the Cortex-M0 code as the part does. The Thor has no hardware way into the bootloader known to work with a dead application, so the recovery layer and the stock bootloader are the only way back.
