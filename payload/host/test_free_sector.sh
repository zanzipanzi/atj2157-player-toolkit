#!/bin/bash
# test_free_sector.sh - WRITES to one erased, unused sector to prove the write path before real data.
#
# Run it on a Linux host inside your actions_flash checkout, next to lib.sh, with the player in ADFU
# and adfus running. Needs: spiwrite.bin spiread.bin spistat.bin and your two dumps.
# See docs/reproduce.md, experiment 4.
#
#   ./test_free_sector.sh
#   T=0x3E3000 RAW=dump_raw.bin PLAIN=dump_plain.bin REF=0xEE000 ./test_free_sector.sh
#
# T must be erased (raw FF) and OUTSIDE the write-protected area. On the tested unit only the top
# 128 KiB (0x3E0000..0x3FFFFF) are not protected, and 0x3E3000 was free there. The firmware keeps
# its settings in the same 128 KiB, so the script stops if T is not completely erased.
set -euo pipefail
cd "$(dirname "$0")"
# shellcheck source=lib.sh
. ./lib.sh

T=${T:-0x3E3000}
REF=${REF:-0xEE000}                 # plaintext source for the scrambler test (a real font sector)
RAW=${RAW:-dump_raw.bin}; PLAIN=${PLAIN:-dump_plain.bin}
need spiread.bin spiwrite.bin spistat.bin
need_image "$RAW"; need_image "$PLAIN"
[ $((T)) -ge $((0x3E0000)) ] || die "$T is inside the protected area, the chip would ignore the write"
FAILED=0

check(){ # NAME FILE_A FILE_B
  if cmp -s "$2" "$3"; then echo "    PASS: $1"; else echo "    FAIL: $1"; FAILED=1; fi
}
write_t(){ # SCRAMBLE FILE
  write_sector "$T" "$1" 0 $ALLOW_ANY 0 "$2"; show_status
  wrote_ok || { echo "    FAIL: the chip did not erase the sector (protected?)"; FAILED=1; }
}

show_spistat
echo "[1] $T must be erased now"
read_flash "$T" $SECTOR 0 pre_raw.bin
head -c $SECTOR /dev/zero | tr '\0' '\377' > ff.bin
cmp -s pre_raw.bin ff.bin || die "$T is not erased, choose another sector"
echo "    ok"

echo "[2] raw write (scrambler off) of a random pattern"
head -c $SECTOR /dev/urandom > pattern.bin
write_t 0 pattern.bin
read_flash "$T" $SECTOR 0 t1_raw.bin
check "raw read-back == pattern" t1_raw.bin pattern.bin

echo "[3] scrambled write of the plaintext of sector $REF"
slice "$PLAIN" "$REF" ref_plain.bin; slice "$RAW" "$REF" ref_raw.bin
write_t 1 ref_plain.bin
read_flash "$T" $SECTOR 1 t2_plain.bin
read_flash "$T" $SECTOR 0 t2_raw.bin
check "descrambled read-back == plaintext" t2_plain.bin ref_plain.bin
check "raw bytes == factory raw bytes of $REF" t2_raw.bin ref_raw.bin

echo "[4] cleanup: erase the sector again"
write_t 0 ff.bin
read_flash "$T" $SECTOR 0 post_raw.bin
check "$T is erased again" post_raw.bin ff.bin

if [ $FAILED = 0 ]; then echo "ALL PASS"; else echo "SOME CHECKS FAILED: do not write real sectors"; exit 1; fi
