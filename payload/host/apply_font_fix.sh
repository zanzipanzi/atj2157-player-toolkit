#!/bin/bash
# apply_font_fix.sh - WRITES the changed firmware sectors: guarded, verified, with a rollback mode.
#
# Run it on a Linux host inside your actions_flash checkout, next to lib.sh, with the player in ADFU
# and adfus running. Needs spiwrite.bin spiread.bin spistat.bin and three 4 MiB images:
#   RAW     dump_raw.bin      what the flash holds NOW, raw
#   PLAIN   dump_plain.bin    what the flash holds NOW, descrambled
#   TARGET  target_plain.bin  the descrambled image you want (made by tools/lfi_replace.py)
# See docs/reproduce.md, experiment 5.
#
#   DRY=1 ./apply_font_fix.sh        every check and a payload dry run, no write command is sent
#   ./apply_font_fix.sh              real write, asks for "yes" before each sector
#   ROLLBACK=1 ./apply_font_fix.sh   write the raw bytes from ORIG_RAW back (scrambler off)
#
# SECTORS: the list lfi_replace.py printed. Font data first, the LFI head 0x11000 LAST.
#   Russian letters only:   0xEE000 0x11000   (default)
#   Russian and Ukrainian:  0xEE000 0xE9000 0xEA000 0x11000
# ORIG_RAW (default: RAW) is the raw image to roll back to.
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck source=lib.sh
. ./lib.sh

RAW=${RAW:-dump_raw.bin}; PLAIN=${PLAIN:-dump_plain.bin}; TARGET=${TARGET:-target_plain.bin}
ORIG_RAW=${ORIG_RAW:-$RAW}
read -r -a SECTORS <<< "${SECTORS:-0xEE000 0x11000}"
DRY=${DRY:-0}; ROLLBACK=${ROLLBACK:-0}
ROLLBACK_CMD="SECTORS=\"${SECTORS[*]}\" ORIG_RAW=$ORIG_RAW ROLLBACK=1 ./apply_font_fix.sh"

need spiread.bin spiwrite.bin spistat.bin
[ $((${SECTORS[-1]})) -eq $((0x11000)) ] || die "0x11000 (LFI head) must be the last sector"

confirm(){ local a; read -r -p "$1 Type yes: " a; [ "$a" = yes ] || die "not confirmed"; }

if [ "$ROLLBACK" = 1 ]; then
  need_image "$ORIG_RAW"
  confirm "ROLLBACK: write the raw bytes of $ORIG_RAW to ${SECTORS[*]}."
  bad=0
  for S in "${SECTORS[@]}"; do
    echo "[rollback] $S"
    slice "$ORIG_RAW" "$S" orig_raw.bin
    write_sector "$S" 0 0 0 $UNPROT orig_raw.bin; show_status
    read_flash "$S" $SECTOR 0 back_raw.bin
    if wrote_ok && cmp -s back_raw.bin orig_raw.bin; then echo "    raw == original: OK"
    else echo "    MISMATCH on $S"; bad=1; fi
  done
  [ $bad = 0 ] || die "rollback is not complete. Do not power off, run it again"
  echo "rollback done"; exit 0
fi

need_image "$RAW"; need_image "$PLAIN"; need_image "$TARGET"
show_spistat

echo "[1] the flash must equal your dumps, raw and descrambled"
for S in "${SECTORS[@]}"; do
  read_flash "$S" $SECTOR 0 cur.bin; slice "$RAW" "$S" expected.bin
  cmp -s cur.bin expected.bin || die "raw $S differs from $RAW"
  read_flash "$S" $SECTOR 1 cur.bin; slice "$PLAIN" "$S" expected.bin
  cmp -s cur.bin expected.bin || die "descrambled $S differs from $PLAIN"
done
echo "    ok"

for S in "${SECTORS[@]}"; do
  echo "[2] dry run $S (no write command)"
  slice "$TARGET" "$S" "target_$S.bin"
  write_sector "$S" 1 1 0 $UNPROT "target_$S.bin"; show_status
  [ "$(status_word 1)" = 16 ] || die "dry run returned error $(status_word 1)"
done
[ "$DRY" != 1 ] || { echo "DRY=1: stopped before any write"; exit 0; }

on_failure(){
  local rc=$?
  [ $rc = 0 ] && return
  echo "STOPPED. If a sector was already written, do NOT power off. Roll back with:"
  echo "  $ROLLBACK_CMD"
}
trap on_failure EXIT

for S in "${SECTORS[@]}"; do
  confirm "[3] REAL WRITE $S."
  write_sector "$S" 1 0 0 $UNPROT "target_$S.bin"; show_status
  read_flash "$S" $SECTOR 1 back.bin
  wrote_ok || die "$S: error $(status_word 1), erase_loops $(status_word 4)"
  cmp -s back.bin "target_$S.bin" || die "$S: read-back differs from the target"
  echo "    $S verified: descrambled read-back == target"
done

echo "[4] all sectors written: ${SECTORS[*]}"
echo "Next, still in ADFU, read the whole flash and compare everything below 0x3E0000 (the player"
echo "writes its settings above it, so differences there are normal):"
echo "  F68=1 OUT=after_plain.bin ./dump_spi.sh && cmp -n $((0x3E0000)) after_plain.bin $TARGET && echo SAME"
