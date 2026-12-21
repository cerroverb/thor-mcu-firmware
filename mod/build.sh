#!/bin/sh
# Builds the modified Thor images from mod/src (README.md); never flashes. Adapted from the Odin 3 decompile, mod/build.sh.
set -eu
TOOLCHAIN=${TOOLCHAIN:-/opt/odin3-mcu-matchcheck/toolchain}
TC=$TOOLCHAIN/ac6/6.18/bin
KEY=${STOCK_FIRMWARE:-/opt/thor-mcu-answer-key/mcuapp_firmware.bin}
FLAGS="--target=arm-arm-none-eabi -mcpu=cortex-m0 -Os -fshort-enums -fshort-wchar -g"
STOCK_STACK=2048
STOCK_SP=0x20001000
IMAGES="recovery recovery-txdma recovery-txdma-link recovery-txdma-link-stick recovery-txdma-link-stick-keys"
cd "$(dirname "$0")"

# compile OBJDIR DEFINES: every src/**/*.c with the build its ledger names (../build/compile.sh)
compile() {
  objdir=$1; defines=$2; fail=0
  mkdir -p "$objdir"
  for src in $(cd src && find . -name "*.c" | sort); do
    dir=$(dirname "$src"); file=$(basename "$src"); obj=$(echo "${src#./}" | tr / _); obj=${obj%.c}
    builds=$(awk -F'\t' -v f="$file" '$4 == f {print $5}' "src/$dir/ledger.tsv" 2>/dev/null | sort -u)
    case $(echo "$builds" | grep -c .) in
      0) build=ac6/6.18 ;;
      1) build=$builds ;;
      *) echo "FAIL $src: the ledger names more than one build"; fail=1; continue ;;
    esac
    "$TOOLCHAIN/$build/bin/armclang" $FLAGS $defines -I"src/$dir" -c "src/$src" -o "$objdir/$obj.o" || { echo "FAIL $src"; fail=1; }
  done
  return $fail
}

# link OBJDIR RECOVERY(0/1) STACK_SIZE: startup and objects to OBJDIR/thor.axf, .bin, .map (../build/link.sh)
link() {
  objdir=$1; recovery=$2; stack=$3
  set -- --pd "__MICROLIB SETA 1" --pd "MOD_STACK_SIZE SETA $stack"
  [ "$recovery" = 1 ] && set -- "$@" --pd "MOD_RECOVERY SETL {TRUE}"
  "$TC/armasm" --cpu=Cortex-M0 --apcs=interwork "$@" \
    -o "$objdir/startup.o" src/startup/startup_gd32e23x.s 2>&1 | grep -v -e A1950W -e "^0 Errors, 1 Warning" || true
  first="$objdir/main_main.o $objdir/i2c_kth_kth57xx.o $objdir/protocol_protocol.o $objdir/i2c_kth_iic_pins.o"
  rest=$(ls "$objdir"/*.o | grep -vxF "$(echo "$first" | tr ' ' '\n')")
  # shellcheck disable=SC2086
  "$TC/armlink" --cpu=Cortex-M0 --library_type=microlib --strict --scatter=thor.sct \
    --map --symbols --list="$objdir/thor.map" --info=sizes,totals,unused --callgraph --callgraph_file="$objdir/callgraph.htm" \
    -o "$objdir/thor.axf" $first $rest > "$objdir/link.log"
  "$TC/fromelf" --bin -o "$objdir/thor.bin" "$objdir/thor.axf"
}

initial_sp() {
  od -An -tx4 -N4 "$1/thor.bin" | tr -d ' '
}

# build NAME DEFINES RECOVERY(0/1): a second link shrinks the stack so the initial SP stays the stock one
build() {
  name=$1; defines=$2; recovery=$3; objdir=work/$name
  rm -rf "$objdir"
  compile "$objdir" "$defines"
  link "$objdir" "$recovery" $STOCK_STACK
  sp=$((0x$(initial_sp "$objdir")))
  stack=$((STOCK_STACK - (sp - STOCK_SP)))
  if [ "$stack" -ne "$STOCK_STACK" ]; then
    link "$objdir" "$recovery" $stack
  fi
  echo "$name: stack $stack bytes (stock $STOCK_STACK)"
  python3 -I tools/check_image.py "$objdir/thor.bin" "$KEY" "$objdir/thor.map"
}

mkdir -p out work
build baseline "" 0
if cmp -s work/baseline/thor.bin "$KEY"; then
  echo "baseline: byte-identical to the stock image $KEY"
else
  echo "FAIL baseline: differs from the stock image (src/ changed after mod/src was copied, or a mod change leaks)"
  exit 1
fi
build recovery "-DMOD_RECOVERY=1" 1
build recovery-txdma "-DMOD_RECOVERY=1 -DMOD_TX_DMA=1" 1
build recovery-txdma-link "-DMOD_RECOVERY=1 -DMOD_TX_DMA=1 -DMOD_LINK_SPEED=1" 1
build recovery-txdma-link-stick "-DMOD_RECOVERY=1 -DMOD_TX_DMA=1 -DMOD_LINK_SPEED=1 -DMOD_STICK_FAST=1" 1
build recovery-txdma-link-stick-keys "-DMOD_RECOVERY=1 -DMOD_TX_DMA=1 -DMOD_LINK_SPEED=1 -DMOD_STICK_FAST=1 -DMOD_KEY_FAST=1" 1
rm -f out/*.bin
for name in $IMAGES; do
  cp "work/$name/thor.bin" "out/thor-mod-$name.bin"
done
(cd out && sha256sum ./*.bin > SHA256SUMS)
ls -l out
