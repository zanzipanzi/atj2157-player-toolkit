#!/bin/bash
# dump_spi.sh - READ-ONLY dump of the ATJ2157 SPI NOR flash (payload spiread.bin).
#
# Run it on a Linux host inside your actions_flash checkout, next to lib.sh and spiread.bin,
# with the player in ADFU and adfus running. See docs/reproduce.md, experiment 2.
#
#   F68=0 OUT=dump_raw.bin   ./dump_spi.sh    bytes as stored on the flash
#   F68=1 OUT=dump_plain.bin ./dump_spi.sh    descrambled by the SPI controller (default)
#
# SIZE (default 4 MiB) and BANK (default 0, pin bank found by spiid) can be changed too.
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck source=lib.sh
. ./lib.sh

F68=${F68:-1}
SIZE=$((${SIZE:-4194304}))
OUT=${OUT:-dump_plain.bin}
CHUNK=$((16 * 1024))
need spiread.bin
[ $((SIZE % 512)) -eq 0 ] || die "SIZE must be a multiple of 512"

: > "$OUT.part"
for ((off = 0; off < SIZE; off += CHUNK)); do
  n=$((SIZE - off < CHUNK ? SIZE - off : CHUNK))
  read_flash "$off" "$n" "$F68" chunk.bin
  cat chunk.bin >> "$OUT.part"
  if [ $(((off + n) % (1024 * 1024))) -eq 0 ]; then echo "read $(((off + n) / 1024 / 1024)) MiB"; fi
done
mv "$OUT.part" "$OUT"
echo "done: $OUT, $(stat -c%s "$OUT") bytes, sha256 $(sha256sum "$OUT" | cut -d' ' -f1)"
