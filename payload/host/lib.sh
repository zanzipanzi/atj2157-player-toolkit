# shellcheck shell=bash
# lib.sh: shared helpers of the host scripts. Source it, do not run it.
#
# Everything here talks to the chip through actions_dump. The rules it enforces:
#   * a payload is loaded again before every run: read_mem2 puts its own copy stub at 0x11E000;
#   * the argument block is written again before every run: RESULT overlaps ARGS[4..5];
#   * an output file is deleted before the command that should create it, so a failed USB command
#     can never be mistaken for success because of a file left over from an earlier run.
# shellcheck disable=SC2034  # some constants are used only by the scripts that source this file

TOOLKIT_VERSION=0.5.0
DUMP=${DUMP:-./actions_dump}
CODE=0x11e000; ARGS=0x120000; DATA=0x120100; SRC=0x121000
SECTOR=4096
UNPROT=0x554E5052      # 'UNPR': volatile unprotect, whitelisted sectors only
ALLOW_ANY=0x414C4C57   # override of the sector whitelist, used only on the free test sector
LOG=${LOG:-host.log}

die(){ echo "ABORT: $*" >&2; exit 1; }

need(){ local f; for f in "$@"; do [ -s "$f" ] || die "file $f is missing or empty"; done; }

# need_image FILE: a full 4 MiB flash image
need_image(){ need "$1"; [ "$(stat -c%s "$1")" -eq 4194304 ] || die "$1 is not a 4 MiB image"; }

# write_args W0 W1 ...: little-endian u32 words -> args.bin, always 7 words (missing ones are 0)
write_args(){
  local i
  for i in 1 2 3 4 5 6 7; do
    local v=$(( ${!i:-0} ))
    # shellcheck disable=SC2059  # the format string is the data
    printf "$(printf '\\x%02x\\x%02x\\x%02x\\x%02x' $((v & 255)) $((v >> 8 & 255)) $((v >> 16 & 255)) $((v >> 24 & 255)))"
  done > args.bin
}

# chip COMMAND...: one actions_dump call; its messages go to $LOG
chip(){ timeout 60 "$DUMP" chip 2157 "$@" >>"$LOG" 2>&1; }

# slice IMAGE ADDR OUT: one 4 KiB sector of an image file
slice(){ dd if="$1" of="$3" bs=$SECTOR skip=$(($2 / SECTOR)) count=1 status=none; }

# read_flash ADDR LEN DESCRAMBLE OUT: read up to 16 KiB; DESCRAMBLE 1 = plaintext, 0 = raw bytes
read_flash(){
  rm -f "$4"
  write_args "$1" "$2" "${BANK:-0}" "$3" 0
  chip write_mem $CODE 0 0 spiread.bin write_mem $ARGS 0 0 args.bin \
       exec_ret $CODE 0 read_mem2 $DATA "$2" "$4" || die "reading $1 failed, see $LOG"
  [ "$(stat -c%s "$4" 2>/dev/null)" = "$(($2))" ] || die "short read at $1, see $LOG"
}

# run_payload FILE BANK SIZE OUT: run a read-only payload and read SIZE bytes of its result block.
# Returns 1 if the player gave no answer or a short one.
run_payload(){
  rm -f "$4"
  write_args "$2"
  chip write_mem $CODE 0 0 "$1" write_mem $ARGS 0 0 args.bin exec_ret $CODE 0 read_mem2 $DATA "$3" "$4" || return 1
  [ "$(stat -c%s "$4" 2>/dev/null)" = "$3" ]
}

# word FILE N: little-endian u32 word N of a file
word(){ od -An -v -tu4 -j $(($2 * 4)) -N 4 "$1" | tr -d ' '; }

# write_sector ADDR SCRAMBLE DRY ALLOW UNPROTECT FILE: run spiwrite, status -> wstat.bin
write_sector(){
  rm -f wstat.bin
  write_args "$1" $SECTOR "${BANK:-0}" "$2" "$3" "$4" "$5"
  chip write_mem $SRC 0 0 "$6" write_mem $CODE 0 0 spiwrite.bin write_mem $ARGS 0 0 args.bin \
       exec_ret $CODE 0 read_mem2 $DATA 56 wstat.bin || die "spiwrite at $1 gave no answer, see $LOG"
  if [ "$(status_word 0)" != $((0x53504957)) ] || [ "$(status_word 8)" != $(($1)) ]; then
    die "spiwrite at $1 returned a wrong status block"
  fi
}

# status_word N: word N of wstat.bin (layout: header of spiwrite.c)
status_word(){ word wstat.bin "$1"; }

show_status(){
  local w; read -r -a w <<< "$(od -An -v -tu4 -w56 wstat.bin)"
  printf '    err=%#x erase_loops=%d prog_loops=%d bytes=%d faults=%d\n' \
    "${w[1]}" "${w[4]}" "${w[5]}" "${w[6]}" "${w[7]}"
  printf '    SR1 before=%#x after=%#x | during the write SR1=%#x SR2=%#x | restored SR1=%#x SR2=%#x\n' \
    "${w[2]}" "${w[3]}" "${w[10]}" "${w[11]}" "${w[12]}" "${w[13]}"
  if ((w[7] & 4)); then
    echo "    WARNING: the write protection is still off. A power cycle should bring it back, but first finish the write"
    echo "    or the rollback: a half written sector must not meet a restart."
  fi
}

# wrote_ok: true only if spiwrite reported no error AND the erase really started.
# A protected sector gives err=0 and erase_loops=0: the chip ignored the command.
wrote_ok(){ [ "$(status_word 1)" = 0 ] && [ "$(status_word 4)" -gt 0 ]; }

show_spistat(){
  echo "[0] JEDEC id and status registers (read only)"
  timeout 30 "$DUMP" chip 2157 simple_exec $CODE spistat.bin -1 2>&1 | tail -4
}
