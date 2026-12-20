#!/bin/sh
# Compiles ../src into obj/ with the compiler build each file's ledger names (ac6/6.18 without a ledger line).
set -u
TOOLCHAIN=${TOOLCHAIN:-/opt/odin3-mcu-matchcheck/toolchain}
FLAGS="--target=arm-arm-none-eabi -mcpu=cortex-m0 -Os -fshort-enums -fshort-wchar -g"
mkdir -p obj
fail=0
for src in $(cd ../src && find . -name "*.c" | sort); do
  dir=$(dirname "$src"); file=$(basename "$src"); name=$(echo "${src#./}" | tr / _); name=${name%.c}
  builds=$(awk -F'\t' -v f="$file" '$4 == f {print $5}' "../src/$dir/ledger.tsv" 2>/dev/null | sort -u)
  case $(echo "$builds" | grep -c .) in
    0) build=ac6/6.18 ;;
    1) build=$builds ;;
    *) echo "FAIL $src: the ledger names more than one build: $(echo $builds)"; fail=1; continue ;;
  esac
  "$TOOLCHAIN/$build/bin/armclang" $FLAGS -I"../src/$dir" -c "../src/$src" -o "obj/$name.o" || { echo "FAIL $src"; fail=1; }
done
exit $fail
