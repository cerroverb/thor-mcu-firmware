Recovery of the AYN Thor controller MCU, what is known and what was shown on the device before and during the flashes of 2026-12-20.

The only software way into the stock bootloader is sub-command 0xE9 inside the application. The stock application queues it, then drv_system_upgrade (0x0800409c) erases the bootloader info page at 0x08002400 (the application valid marker) and resets (docs/firmware-overview.md). The bootloader then stays resident and runs its update protocol (0xEA ready, 0xEB file info, data frames of 256 bytes, 0xED finish, 0xEE done). A hung or crashing application closes that door, so every modified image carries a recovery layer before anything new runs (mod/README.md change 1).

Stock round trip on the Thor (docs/device-tests/2026-12-20-thor-flash-steps.md)
- The stock application answered GET_VERSION with V02.09.001.01 of 2025-09-05.
- After 0xE9 it answered 0xEA, and the bootloader answered GET_VERSION with B02.01.001.01 of 2023-10-07, the same version as on the Odin 3.
- It still answered after power_cycle with the marker erased.
- The stock image was flashed back through it in 76 frames, the bootloader answered 0xEE, started the application by itself, and the application sent 218 reports/s.
- The round trip was done before any modified image.

Boot record of the modified images
- The recovery layer keeps a boot record at 0x20001000, the address ThorOS uses on the Thor above the 4 KB that the bootloader zero-fills (AYNThorOS/thor-gamepad-mcu docs/DESIGN.md). The stock image links nothing above 0x20001000, its initial stack pointer.
- On the Thor the 0xF0 status read boot_count 1 and a record after the first flash of step 1, and boot_count 2 after the mod's own 0xE9 and a second flash of the same image. So the record survives the Thor bootloader.
- The later steps read boot_count 3, 4 and 6, boot_failures 0, no fault.
- The record is 36 bytes. Its last 4 bytes lie outside the 32 bytes that ThorOS describes, and the boot count above shows that they survived too.

Host control lines
- Armada's gamepad node uses enable-gpios TLMM GPIO 12, which switches the AW3911 level shifter, and vdd-supply vdd_mcu_3v3 (TLMM GPIO 99), which is always-on and shared with the two LED drivers. So the host cannot cut the MCU supply, and power_cycle cycles only the level shifter. Whether the MCU loses power in it is not known.
- The stock AYN device tree names TLMM GPIO 0 moorechip,reset-gpio and TLMM GPIO 1 moorechip,boot-gpio. Armada does not describe either. Read on the Thor while the stock application ran, GPIO 0 is an input without pull and reads high, GPIO 1 an input with keeper and reads high.
- GPIO 0 is likely the MCU reset line, as the stock driver pulses it (inference). A reset alone restarts the same image and does not help an image that hangs.
- Whether GPIO 1 reaches BOOT0 is not known. No schematic or board photo was found. The GD32E23x user manual latches BOOT0 at reset and starts the ROM loader with BOOT0 high, and the GD32E230 datasheet lists USART1 on PA2/PA3, the host link, as a ROM loader port. So if GPIO 1 were BOOT0 the host UART could reach the ROM loader without any application (inference). Not tried.
- No public dump or description of the stock bootloader exists, and no power-on listen window, key chord or other entry is known. With a dead application and a lost boot record there is no known way back.

How the flashes were done
- Stock round trip first, then one change per image (steps 1 to 4 of the device test).
- Every image passed mod/tools/check_image.py (size inside the 22 KB application area, stock initial SP and vector layout) and the emulator tests in mod/test, including 0xE9 byte by byte in the receive interrupt and the failed-boot escalation across emulated resets with the first 4 KB zeroed.
- The stock file stayed staged on the device as the rollback image, and every flash ended with a probe of the version and the report rate.
