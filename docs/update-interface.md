Kernel update interface for the AYN Thor controller MCU in the rsinput driver of Armada (cerroverb/armada-rsinput, branch mcu-update, patches 1325 to 1328), as used for every flash on the Thor since 2026-12-20.

Where it lives
- Patch 1325-input-rsinput-optional-update-path-for-the-stock-mcu-bootloader.patch, then 1326 (link_baud), 1327 (report_rate) and 1328 (decoded diagnostic counters in mcu_status). All are off by default.
- The flow, frames and timeouts are ported from thor-gamepad.c in AYNThorOS/android_kernel_ayn_common-modules 8bb8fe8 (GPL-2.0-only). The file info CRC follows the stock updater as decoded in portare-ch/portareos issue 447.

What is inert
- Module parameter mcu_update, default 0. Without it the module behaves as the normal driver.
- With mcu_update=1 the driver creates /sys/bus/serial/devices/serial1-0/mcu_update (mode 0600, root only) and the read-only report_rate. On the Thor serial1-0 is the serdev client of the gamepad node on 89c000.serial. Nothing runs at load. A step runs only when a word is written to mcu_update.
- While a step runs, the gamepad releases every key and axis and stops reporting, and the normal input path is restored when the step ends. The write returns when the step ends, its exit status is the step result and the summary is in the kernel log. A running step refuses system sleep.

Words
- probe. GET_VERSION for 2 s, each request waiting up to 500 ms for its answer. The application answers with its version, the bootloader with a text starting with B. When the application answers, the driver sends set_parameter as at load and counts the reports of 1 s (at least 10 expected). After a flash the version must match the image.
- power_cycle. Closes the UART, turns the enable line and the supply off for 1 s, powers the MCU as at load and runs probe. On the Thor the supply is always-on, so only the enable line of the level shifter changes (docs/recovery.md).
- enter_bootloader. Sends 0xE9 once, only while the application answers, and waits 3 s for 0xEA.
- flash. Loads rsinput-mcu-update.bin through the kernel firmware loader and checks its size (a multiple of 4 inside the 22 KB application area), the initial SP (8-byte aligned inside the first 6 KB of SRAM) and the reset vector (odd and inside the image). Runs only while the bootloader answers. Then 0xE9 and 0xEA, a wait for a quiet line, 0xEB with size and CRC-16/XMODEM, the image in 256-byte frames each acknowledged within 2 s, 0xED and 0xEE, a NOP and probe. When a try fails with the bootloader resident before the whole image was sent, flash runs power_cycle, waits 3 s and tries once more.
- mcu_status. Sends the status request 0xF0 of the modified firmware and waits 500 ms. The stock firmware logs 0xF0 as an unknown sub-command and sends nothing, which the line reports.
- abort stops a running step at the next check. status writes the state to the kernel log.
- report_rate (patch 1327). Reading it counts the report frames with a valid checksum that reach the input device over one second.

Result codes (exit status of the write)
- 0 done. EPERM flash while the application answers, nothing sent. ENODEV no answer to GET_VERSION. EIO version mismatch, fewer than 10 reports, or no 0xEA. ETIMEDOUT a reply did not arrive. EAGAIN power_cycle needed. ECANCELED abort. EINVAL unknown word or an image that fails the checks. EBUSY another step runs.
- A missing image file gives the loader's ENOENT (-2) before anything is sent, which happened on the Thor when the firmware search path was not set.

Use on the Thor (docs/device-tests/2026-12-20-thor-flash-steps.md, commands in README.md)
- The image is staged in a folder that is written to /sys/module/firmware_class/parameters/path, under the name rsinput-mcu-update.bin.
- The module is reloaded with mcu_update=1, then enter_bootloader and flash are written. probe and report_rate gave the rates in the device tests.
- After the flash the module is reloaded without mcu_update and, for the modified image, with link_baud=1000000.

Fast link (patch 1326)
- With link_baud set, the driver asks the MCU for the rate with sub-command 0xF1 after set_parameter at every power on and follows it after the answer. The stock firmware logs 0xF1 as unknown and never answers, so the link stays at 115200.
- On the Thor the modified image ran at 1000000 baud through the AW3911 level shifter. The Thor's host UART hands received bytes over only after an idle gap or with a full buffer, so an image that fills the 115200 line with reports delays the 0xF1 answer past the MCU's 200 ms window. Change 3 of mod/ therefore sends no reports while a switch waits for the host's first frame at the new rate.
- Every step except mcu_status first takes the link back to 115200, so flashing always runs at 115200.
