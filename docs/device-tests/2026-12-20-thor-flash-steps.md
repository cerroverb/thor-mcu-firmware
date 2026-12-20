Flash steps on the Thor, 2026-12-20. Armada 20261218.f5af3ab, kernel 7.2.6. armada-rsinput branch mcu-update (patches 1325 to 1328) loaded with mcu_update=1 on serial1-0.

1. Probe on stock. Application V02.09.001.01 of 2025-09-05, 216 reports/s.
2. enter_bootloader. 0xEA, the stock application erased the info page. The probe found the bootloader B02.01.001.01 2023-10-07, the same as on the Odin 3.
3. power_cycle. The MCU supply stays on (vdd_mcu_3v3 always-on), the enable line was cycled and the bootloader still answered. Whether the MCU really lost power is not known.
4. Flash of the stock file (sha256 af2b2d29..., 76 frames). 0xEE, the bootloader started the application by itself, 218 reports/s. The stock round trip works. A first try returned -2 with nothing sent, because the firmware search path was not set.
5. Step 1, recovery layer (sha256 3706b216..., 20608 bytes). Runs, 220 reports/s, the 0xF0 status read boot_count 1 and a record. The mod's own 0xE9 entered the bootloader and the same image was flashed again, boot_count 2. The boot record at 0x20001000 survives the bootloader on the Thor.
6. Step 2, TX DMA (sha256 60654d68..., 20728 bytes). 253 to 256 reports/s at 115200 (model 243 to 253), steady after 20 s, boot_count 3.
7. Step 3, link speed (sha256 c722c8a4..., 21440 bytes). Link at 1000000 baud through the AW3911 level shifter, 335 to 336 reports/s (model 339), boot_count 4.
8. Step 4, fast stick math (sha256 4e1509be..., 22384 bytes). Runs, about 470 reports/s at 115200, but the link request failed 8 times in a row. The MCU answered 0xF1 with OK, but the host UART handed the reply over about 340 ms later, after the 200 ms switch window, because the reports filled the 115200 line with no idle gap. The Thor's geni UART hands received bytes over only after an idle gap or with a full buffer. Step 3 left gaps, so it was not affected.
9. Fix in change 3. No reports while a switch waits for the host's first frame at the new rate. Step 4b (sha256 acea7f5e..., 22400 bytes). Link at 1000000 baud on 3 of 3 loads, 969 to 971 reports/s, 968 to 972 over two minutes, boot_count 6, boot_failures 0, no fault.
10. Normal use. The same rsinput build loaded with link_baud=1000000 and without mcu_update. Link at 1000000 baud, motion sensors present, 971 UART interrupts per second.

The Thor runs step 4b since then.
10. Step 4c (sha256 63340b66..., 22432 bytes), change 7 without the microlib 64-bit multiply and memcmp, flashed 2026-12-21. 945 to 946 reports/s over two minutes at 1000000 baud, boot_failures 0, no fault.
