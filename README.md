Controller firmware mod for the AYN Thor, and the matching decompile of the stock firmware it is built from. About 963 reports per second instead of 215, and button changes are sent at once. The stock firmware image is not included, the patcher builds the images from your own stock file.

| AYN Thor | stock | mod (recommended) |
|---|---|---|
| reports/s at rest | 214-216 | 963-964 |
| reports/s over two minutes | | 963-964 |
| link to the host | 115200 baud | 1000000 baud |
| failed boots in the boot record | | 0 |

- Buttons are sampled at 5 kHz and a change is sent at once (idea from AYNThorOS/thor-gamepad-mcu). In the emulator a press is on the wire after a median 0.36 to 0.39 ms instead of 0.57 to 0.66 ms. A microphone tap test on the Thor gave a median of 2.51 against 2.35 ms (it cannot resolve this), with a shorter slow tail (p90 3.30 against 3.69 ms, worst 6.02 against 9.92 ms).
- The image without the fast buttons gave 945-946/s, the one without the fast stick math 335-336/s, on the same link.
- The stick values are the ones the stock firmware sends for the same sensor bytes (tested on 2185029 inputs in the emulator, mod/README.md).

Needs Armada with the rsinput patches 1325 to 1328 (cerroverb/armada-rsinput, branch mcu-update) and the stock /vendor/firmware/mcuapp_firmware.bin (09.001.01, sha256 af2b2d2938cd79f2c14fc574790bb6798fcde9d18e2822e4bf0b8f4f964b9766).

To rebuild the decompile and the images from source instead, set TOOLCHAIN to your Arm Compiler 6.18 folder (holding ac6/6.18/bin) and STOCK_FIRMWARE to your stock file, then run build/link.sh and mod/build.sh (docs/BUILD.md).

```
echo "=== build the images from the stock file ==="
python3 -I patcher/apply_patch.py mcuapp_firmware.bin
```

Use thor-controller-mod.bin. thor-controller-mod-no-key-fast.bin is the same without the fast buttons, thor-controller-mod-no-stick-math.bin also without the fast stick math. ~/rsinput.ko below is the armada-rsinput module for your kernel.

```
echo "=== stage the image ==="
sudo install -D -m 0644 patcher/out/thor-controller-mod.bin /var/opt/thor-mcu-firmware/rsinput-mcu-update.bin
echo -n /var/opt/thor-mcu-firmware | sudo tee /sys/module/firmware_class/parameters/path
echo "=== flash ==="
sudo rmmod rsinput
sudo insmod ~/rsinput.ko mcu_update=1
echo enter_bootloader | sudo tee /sys/bus/serial/devices/serial1-0/mcu_update
echo flash | sudo tee /sys/bus/serial/devices/serial1-0/mcu_update
echo "=== reload with the fast link, expect mcu link at 1000000 baud ==="
sudo rmmod rsinput
sudo insmod ~/rsinput.ko link_baud=1000000
sudo dmesg | grep "mcu link at" | tail -n 1
```

Flash the stock file the same way to go back. If a flash fails, the bootloader stays resident and the flash can be repeated.

src/ is the matching decompile of the stock application (09.001.01), with per-group ledgers (address, size, function, file, compiler and flags) and symbols.txt. build/link.sh gives an image identical to the stock one, 19376 of 19376 bytes, and all 153 functions match one by one with tools/matchcheck.py (Arm Compiler 6.18). docs/ has how to build and check it and how the firmware works. VENDOR-FILES.md says where to get the stock image.

Tested on one Thor. Use at your own risk.

Thanks to AYNThorOS/thor-gamepad-mcu (BSD-3-Clause) for the recovery, link and stick math code, and portare-ch/portareos issue 447 for the update protocol notes.

GPL-3.0-or-later for my own code, except mod/src which is MIT (mod/src/LICENSE) so it can be built into AYN's firmware. Ported files keep their licences (SPDX lines, mod/src/recovery/LICENSE-ThorOS). The GD32E23x library and startup file keep their BSD-3-Clause headers. The decompiled firmware code in src/ and the stock files mod/src builds on reproduce AYN's program and are not licensed by me. The stock image itself is not part of this repository.
