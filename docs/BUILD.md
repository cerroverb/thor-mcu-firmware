Rebuilding the stock Thor controller application from the decompiled source and checking it byte for byte. The decompiled source (src/ and the stock files under mod/src) is AYN's code and is not part of this repository, so these steps need a copy of it in the working tree.

The result is build/thor.bin, 19376 bytes, sha256 af2b2d2938cd79f2c14fc574790bb6798fcde9d18e2822e4bf0b8f4f964b9766, the stock mcuapp_firmware.bin 09.001.01 of the Thor. The image is linked at 0x08002800, behind the 10 KB bootloader, which is not part of it.

The tools are these.

- Arm Compiler for Embedded 6.18 (build 22), Linux aarch64, root-owned under /opt/odin3-mcu-matchcheck/toolchain/ac6/6.18 (the path the Odin 3 mod uses). Its include and lib folders equal those of the Arm Compiler 6.18 in Keil MDK 5.37. armclang, armasm, armlink and fromelf are used.
- GigaDevice GD32E23x firmware library V1.0.0 and startup file V1.0.0 (BSD-3-Clause), part of the decompiled tree.
- Python 3 for build/compare.py and python-capstone for tools/functions.py. The cmp and sha256sum checks need neither.
- The stock image, root-owned and read-only, at /opt/thor-mcu-answer-key/mcuapp_firmware.bin. It is only compared against, never used as build input. TOOLCHAIN (the folder holding ac6/6.18/bin) and STOCK_FIRMWARE override both paths for build/link.sh, build/compile.sh, mod/build.sh and mod/test/run_tests.py.

The compiler and linker settings are these.

- armclang --target=arm-arm-none-eabi -mcpu=cortex-m0 -Os -fshort-enums -fshort-wchar -g for every src/**/*.c.
- armasm --cpu=Cortex-M0 --apcs=interwork --pd "__MICROLIB SETA 1" for src/startup/startup_gd32e23x.s.
- armlink --cpu=Cortex-M0 --library_type=microlib --strict --scatter=build/thor.sct, then fromelf --bin. thor.sct is the Keil default layout for IROM1 0x08002800 size 0xD800 and IRAM1 0x20000000 size 0x2000.
- The object order on the armlink command line decides only the order of the string pool. main.o, kth57xx.o, protocol.o and iic_pins.o go first, then all others. build/link.sh does this.

The image fixes a few layout facts.

- RW is 0x68 bytes, ZI 0xf98 bytes from 0x20000068, the 0x800 stack follows from 0x20000800, so the initial SP is 0x20001000.
- RW and ZI objects are placed by section name in ASCII order, which fixes the names of a few variables.
- The string pool has three sorted runs before the iic_pins strings, from main.o, kth57xx.o and protocol.o.

The build and the checks, from the repository root.

```
echo "=== build and compare, the second line must read in place 19376/19376 bytes equal ==="
build/link.sh
echo "=== the file itself ==="
cmp build/thor.bin /opt/thor-mcu-answer-key/mcuapp_firmware.bin && sha256sum build/thor.bin
echo "=== per function, 153 functions in the ledgers ==="
cat src/symbols.txt src/*/symbols.txt > /tmp/thor-symbols.txt
for l in src/ledger.tsv src/*/ledger.tsv; do python3 -I tools/matchcheck.py --ledger=$l --symbols=/tmp/thor-symbols.txt --jobs=2 | tail -n 1; done
```

Result on 2026-12-20. 19376/19376 bytes equal in place, cmp silent, ledgers 1 of 1, 67 of 67, 47 of 47, 25 of 25 and 13 of 13, 153 of 153 in total. The "total with addresses mapped" line of compare.py reads lower (17814) because build/libnames.txt does not name every microlib function. cmp is the authority.
