#!/bin/sh
# Builds the stock image from src/ and compares it with the stock file (docs/BUILD.md).
set -eu
TC=${TOOLCHAIN:-/opt/odin3-mcu-matchcheck/toolchain}/ac6/6.18/bin
KEY=${STOCK_FIRMWARE:-/opt/thor-mcu-answer-key/mcuapp_firmware.bin}
cd "$(dirname "$0")"
# key function starts and extents (BL and vector targets), for the comparison
python3 -I ../tools/functions.py "$KEY" > key-functions.txt
# firmware addresses of every name in src (symbol files and ledgers), for the comparison
{ cat ../src/symbols.txt ../src/*/symbols.txt
  cat ../src/ledger.tsv ../src/*/ledger.tsv | awk -F'\t' 'NF>3 {printf "%08x %s\n", strtonum("0x" $1)+1, $3}'
  cat libnames.txt
} | grep -v '^#' | grep . | sort -u > names-all.txt
rm -rf obj
./compile.sh
"$TC/armasm" --cpu=Cortex-M0 --apcs=interwork --pd "__MICROLIB SETA 1" -o obj/startup.o ../src/startup/startup_gd32e23x.s 2>&1 | grep -v -e A1950W -e "^0 Errors, 1 Warning" || true
# the input order sets only the string pool order, so the objects with strings go first in image order
FIRST="obj/main_main.o obj/i2c_kth_kth57xx.o obj/protocol_protocol.o obj/i2c_kth_iic_pins.o"
REST=$(ls obj/*.o | grep -vxF "$(echo "$FIRST" | tr ' ' '\n')")
"$TC/armlink" --cpu=Cortex-M0 --library_type=microlib --strict --scatter=thor.sct \
  --map --symbols --list=thor.map --info=sizes,totals,unused -o thor.axf $FIRST $REST
"$TC/fromelf" --bin -o thor.bin thor.axf
python3 -I compare.py thor.bin "$KEY" thor.axf key-functions.txt names-all.txt
