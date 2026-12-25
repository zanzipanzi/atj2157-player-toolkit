#!/bin/bash
# check_player.sh: READ-ONLY check of a newly bought player: does it suit the experiments of this toolkit?
#
# Run it on a Linux host inside your actions_flash checkout, next to lib.sh, dump_spi.sh, adfus.bin, spiid.bin,
# spistat.bin and spiread.bin. Connect the player in the normal USB disk mode and unmount its disks.
# See docs/reproduce.md, experiment 1.
#
#   sudo ./check_player.sh
#
# It stops at the first result that makes the next step unsafe or pointless:
#   1. USB id and number of disks     2. chip id           3. boot ROM
#   4. search for SPI NOR             5. flash id and status registers
#   6. two raw reads of the flash     7. fingerprint of a scrambled block of zeros
#
# Exit code: 0 suitable, 3 not suitable, 4 not determined, 1 the check did not start.
# Everything goes to a new folder $OUTDIR (default check_DATE_TIME): report.txt, host.log, the ROM and the two raw
# images. The images are your first backup. They are vendor firmware: keep them and never publish them.
#
# Nothing is erased, programmed or written to the status registers. Steps 3 to 7 load programs into the chip RAM.
# (unverified) The script ran only on the simulator. Its programs and commands ran on real players before.
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck source=lib.sh
. ./lib.sh

OUTDIR=${OUTDIR:-check_$(date +%Y%m%d_%H%M%S)}
SYSFS=${SYSFS:-/sys}; MOUNTS=${MOUNTS:-/proc/mounts}
USB_WAIT=${USB_WAIT:-30}               # seconds to wait for the player on USB
KNOWN_ROM=e0bbf3b2a7e8154430c594dc7440925ed82b2c1b93c08232a5675b8d29a52590
ZERO_BLOCK='\x91\x42\x17\xdc\x0c\x9f\x1c\x09'   # the first bytes of 512 scrambled zeros on player 1

need spiid.bin spistat.bin spiread.bin adfus.bin dump_spi.sh
[ ! -e "$OUTDIR" ] || die "$OUTDIR already exists, choose another OUTDIR"
mkdir -p "$OUTDIR"
REPORT=$OUTDIR/report.txt
export LOG=$OUTDIR/host.log

record(){ printf '%-25s %s\n' "$1:" "$2" | tee -a "$REPORT"; }

finish(){ # EXIT_CODE VERDICT REASON
  echo
  record VERDICT "$2"
  record reason "$3"
  echo "report: $REPORT"
  if [ "${IN_ADFU:-0}" = 1 ]; then
    echo "The player stays in service mode. To leave it: unplug the cable, move the slider, press the centre button."
  fi
  exit "$1"
}
suitable(){ finish 0 "suitable" "$1"; }
not_suitable(){ finish 3 "not suitable" "$1"; }
not_determined(){ finish 4 "not determined" "$1"; }

sha(){ sha256sum "$1" | cut -d' ' -f1; }

record_tools(){
  local f
  record date "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  record toolkit "$TOOLKIT_VERSION"
  record system "$(uname -sr), bash $BASH_VERSION"
  for f in "$DUMP" adfus.bin spiid.bin spistat.bin spiread.bin check_player.sh dump_spi.sh lib.sh; do
    record "tool $(basename "$f")" "$(sha "$f")"
  done
}

# Sets DEVICE (its folder in sysfs) and PRODUCT_ID of the only Actions device.
find_player(){
  local d found=()
  for d in "$SYSFS"/bus/usb/devices/*/; do
    if [ "$(cat "$d/idVendor" 2>/dev/null)" = 10d6 ]; then found+=("$d"); fi
  done
  [ ${#found[@]} -gt 0 ] || not_determined "no player on USB (vendor id 10d6)"
  [ ${#found[@]} -eq 1 ] || not_determined "more than one Actions device on USB, connect only the new player"
  DEVICE=${found[0]}
  PRODUCT_ID=$(cat "$DEVICE/idProduct")
}

check_usb(){
  local disks name
  echo "[1] USB id and disks"
  find_player
  record "USB id" "10d6:$PRODUCT_ID"
  case $PRODUCT_ID in
    10d6) IN_ADFU=1; record disks "not checked, the player is already in service mode"; return;;
    1101) ;;
    *) not_determined "unexpected USB id 10d6:$PRODUCT_ID";;
  esac
  record "USB name" "$(cat "$DEVICE/manufacturer" "$DEVICE/product" 2>/dev/null | paste -sd' ')"
  mapfile -t disks < <(find "$DEVICE" -type d -path '*/block/*' -prune | sort)
  record disks "${#disks[@]}"
  for name in "${disks[@]}"; do
    record "disk $(basename "$name")" "$(($(cat "$name/size") * 512)) bytes"
    if grep -qE "^/dev/$(basename "$name")[0-9p]* " "$MOUNTS"; then
      not_determined "$(basename "$name") is mounted, unmount it and run the check again"
    fi
  done
}

check_chip(){
  local answer id
  echo "[2] chip id"
  if [ "${IN_ADFU:-0}" = 0 ]; then
    timeout 60 "$DUMP" --wait "$USB_WAIT" --id 10d6:1101 adfu_reboot >>"$LOG" 2>&1 \
      || not_determined "adfu_reboot failed, see $LOG"
    IN_ADFU=1
  fi
  answer=$(timeout 60 "$DUMP" --wait "$USB_WAIT" adfu_info 2>&1 | tee -a "$LOG") \
    || not_determined "adfu_info gave no answer, see $LOG"
  id=$(sed -n 's/^00 43 41 44 46 55 44 \(.. ..\).*/\1/p' <<< "$answer")
  [ -n "$id" ] || not_determined "adfu_info gave an unknown answer, see $LOG"
  [ "$id" = "30 51" ] || { record "chip id" "$id"; not_suitable "the chip id is $id, not 30 51 (ATJ2157)"; }
  record "chip id" "$id (ATJ2157)"
}

confirm_programs(){
  local answer=
  echo
  echo "The next steps load small programs into the RAM of the chip. The flash is only read. A program that hangs"
  echo "can leave the player unresponsive until it is restarted or its battery runs out."
  read -r -p "Type yes to go on: " answer || true
  echo
  [ "$answer" = yes ] || not_determined "not confirmed, no program was loaded"
}

check_rom(){
  local expected=${SIM_ROM_SHA256:-$KNOWN_ROM} rom=$OUTDIR/rom.bin
  echo "[3] boot ROM"
  if [ "$expected" != "$KNOWN_ROM" ]; then record "expected ROM" "$expected (simulator, not a real player)"; fi
  chip simple_switch 0x118000 adfus.bin || not_determined "adfus did not start, see $LOG"
  chip read_mem2 0 0x10000 "$rom" || not_determined "the boot ROM was not read, see $LOG"
  [ "$(stat -c%s "$rom" 2>/dev/null)" = 65536 ] || not_determined "the boot ROM was read only in part, see $LOG"
  record "boot ROM SHA-256" "$(sha "$rom")"
  [ "$(sha "$rom")" = "$expected" ] \
    || not_suitable "the boot ROM is different, the programs of this toolkit call fixed ROM addresses"
}

find_spi_nor(){
  local out=$OUTDIR/spiid_result.bin b
  echo "[4] search for SPI NOR"
  run_payload spiid.bin 0 96 "$out" || not_determined "spiid gave no answer, see $LOG"
  if [ "$(word "$out" 0)" != $((0x53504944)) ] || [ "$(word "$out" 23)" != $((0x454E4400)) ]; then
    not_determined "spiid returned a wrong block"
  fi
  BANK=
  for b in 0 1 2; do
    record "spiid bank $b" "$(printf 'ROM verdict %d (0 = present), id word %#x' \
      "$(word "$out" $((3 + 6 * b)))" "$(word "$out" $((4 + 6 * b)))")"
    if [ -z "$BANK" ] && [ "$(word "$out" $((3 + 6 * b)))" = 0 ]; then BANK=$b; fi
  done
  [ -n "$BANK" ] || not_suitable "no SPI NOR on any of the three pin banks"
  export BANK
  record "SPI NOR pin bank" "$BANK"
}

read_flash_id(){
  local out=$OUTDIR/spistat_result.bin id
  echo "[5] flash id and status registers"
  run_payload spistat.bin "$BANK" 36 "$out" || not_determined "spistat gave no answer, see $LOG"
  if [ "$(word "$out" 0)" != $((0x53544154)) ] || [ "$(word "$out" 8)" != $((0x444E4544)) ]; then
    not_determined "spistat returned a wrong block"
  fi
  id=$(printf '%02x %02x %02x' "$(word "$out" 1)" "$(word "$out" 2)" "$(word "$out" 3)")
  record "JEDEC id" "$id"
  record "SR1 SR2 SR3" "$(printf '0x%02x 0x%02x 0x%02x' "$(word "$out" 5)" "$(word "$out" 6)" "$(word "$out" 7)")"
  # the third byte is the power of two of the size: 0x10 = 64 KiB ... 0x16 = 4 MiB ... 0x18 = 16 MiB
  if [ "$(word "$out" 3)" -lt 16 ] || [ "$(word "$out" 3)" -gt 24 ]; then
    not_determined "the JEDEC id $id does not give a flash size from 64 KiB to 16 MiB"
  fi
  SIZE=$((1 << $(word "$out" 3)))
  record "flash size" "$SIZE bytes"
}

read_twice(){
  local n
  echo "[6] two raw reads of the whole flash"
  for n in 1 2; do
    F68=0 SIZE=$SIZE OUT=$OUTDIR/flash_raw_$n.bin ./dump_spi.sh || not_determined "raw read $n failed, see $LOG"
    record "raw read $n SHA-256" "$(sha "$OUTDIR/flash_raw_$n.bin")"
  done
  cmp "$OUTDIR/flash_raw_1.bin" "$OUTDIR/flash_raw_2.bin" >>"$LOG" 2>&1 \
    || not_determined "the two reads differ, see $LOG"
}

find_fingerprint(){
  local count
  echo "[7] fingerprint of a scrambled block of zeros"
  count=$({ LC_ALL=C grep -obUaP "$ZERO_BLOCK" "$OUTDIR/flash_raw_1.bin" || true; } \
    | LC_ALL=C awk -F: '$1 % 512 == 0 { n++ } END { print n + 0 }')
  if [ "$count" -gt 0 ]; then
    record "zero block fingerprint" "found in $count blocks"
    record scrambler "the same constants as in player 1"
  else
    record "zero block fingerprint" "not found"
    record scrambler "other constants, or no blocks of zeros. This is a finding, not a fault"
  fi
}

record_tools
check_usb
check_chip
confirm_programs
check_rom
find_spi_nor
read_flash_id
read_twice
find_fingerprint
echo
echo "The hardware service key is not checked here. Never write to a player without a key that you have tried yourself."
suitable "ATJ2157 with the known boot ROM and SPI NOR, two equal raw reads"
