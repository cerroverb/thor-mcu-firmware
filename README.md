Controller firmware mod for the AYN Thor. About 945 reports per second instead of 215. No AYN code or bytes are included, the patcher builds the images from your own stock firmware.

| AYN Thor | stock | mod (recommended) |
|---|---|---|
| reports/s at rest | 214-216 | 945-946 |
| reports/s over two minutes | | 945-946 |
| link to the host | 115200 baud | 1000000 baud |
| failed boots in the boot record | | 0 |

- The image without the fast stick math gave 335-336/s on the same link.
- The stick values are the ones the stock firmware sends for the same sensor bytes (tested on 2185029 inputs in the emulator, mod/README.md).

Needs Armada with the rsinput patches 1325 to 1328 (cerroverb/armada-rsinput, branch mcu-update) and the stock /vendor/firmware/mcuapp_firmware.bin (09.001.01, sha256 af2b2d2938cd79f2c14fc574790bb6798fcde9d18e2822e4bf0b8f4f964b9766).

```
echo "=== build the images from the stock file ==="
python3 -I patcher/apply_patch.py mcuapp_firmware.bin
```

Use thor-controller-mod.bin. thor-controller-mod-no-stick-math.bin is the same without the fast stick math. ~/rsinput.ko below is the armada-rsinput module for your kernel.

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

How the stock firmware works is described in docs/, from a matching decompile that is not published.

Tested on one Thor. Use at your own risk.

Thanks to AYNThorOS/thor-gamepad-mcu (BSD-3-Clause) for the recovery, link and stick math code, and portare-ch/portareos issue 447 for the update protocol notes.

GPL-3.0-or-later for my own code, except mod/src which is MIT (mod/src/LICENSE) so it can be built into AYN's firmware. Ported files keep their licences (SPDX lines, mod/src/recovery/LICENSE-ThorOS). The stock firmware belongs to AYN and is not part of this repository.
