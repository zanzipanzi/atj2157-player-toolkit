/*
 * spiwrite.c: GUARDED, bounded SPI-NOR 4 KiB sector writer for ATJ2157.
 *
 * Runs after adfus (0x118000) via adfus CMD_ADFU_EXEC at 0x11e000.
 *
 * ARGS @0x120000 (u32):
 *   [0] flash_addr   (MUST be 4 KiB aligned)
 *   [1] len          (MUST be 4096)
 *   [2] bank         (0..2)
 *   [3] scramble     (1 = data goes through the TX scrambler, CTL 0x2000; 0 = raw)
 *   [4] dry_run      (1 = run the checks, send no 0x04/0x50/0x01/0x06/0x20/0x02)
 *   [5] allow_any    (0x414C4C57 overrides the sector whitelist)
 *   [6] unprotect    (0x554E5052 'UNPR' = volatile-unprotect a whitelisted sector)
 *   RESULT (0x120010) overlaps ARGS[4..5]: write the whole block before every exec.
 * SRC  @0x121000 : 4096 bytes to write: PLAINTEXT if scramble=1, raw bytes if 0.
 *   0x121000..0x121FFF is above ARGS, RESULT and the 56 status bytes in DATA, and
 *   clear of adfus (0x118000-0x11BFFF) and the code image (0x11E000-0x11FFFF).
 *
 * Whitelist: only {0x11000, 0xE9000, 0xEA000, 0xEE000} (the LFI head/dir sector
 * and the three changed NEW_M.FNT index/glyph sectors) unless ARGS[5] is the
 * override. This protects MBREC/BREC and the rest of the LFI. The list belongs to
 * firmware 1.101.56.
 *
 * Sequence: WREN (0x06), sector erase (0x20), bounded WIP poll, then for each
 * 512-byte block two page programs (0x02), each with its own WREN and WIP poll.
 *
 * SCRAMBLER: CTL 0x2000 is set only around the program DATA bytes. Opcode, address,
 * WREN, erase and all status reads run with it off. It restarts at every command,
 * while the reader treats a 512-byte block as ONE stream. So page A is sent as 256
 * bytes, and page B as 512 bytes (A then B) at the address of page B: the 256-byte
 * page buffer wraps and keeps the last 256 bytes, which were scrambled in the right
 * state. Tested on a free sector of the tested unit: the raw bytes came out equal to
 * the factory raw bytes. (Setting 0x1000 instead does nothing on a write.)
 *
 * Block protection: with 'UNPR' on a whitelisted sector, a VOLATILE status write
 * (0x04, 0x50, then 0x01 <SR1> <SR2>, never WREN) clears SR1 bits 2..6 and SR2 CMP,
 * and the original values are put back before returning. This is meant to leave the
 * non-volatile bits alone, so that a power cycle also brings the protection back.
 * WEL is already set after ADFU entry (SR1 = 0x0A), and it is not known whether 0x50
 * selects the volatile copy in that state. So 0x04 clears WEL first, and 0x50 and 0x01
 * are sent only after SR1 shows WEL = 0 and WIP = 0. (unverified) This order ran only on
 * the simulator. The write on the tested unit was made without 0x04.
 * After a timeout the chip may still be busy, and a busy chip ignores all of this. So the
 * restore waits for it, up to the same bound, and DATA[7] says if the protection is off.
 * WITHOUT 'UNPR' a protected sector is NOT reported as an error: the chip ignores
 * the erase and program commands, WIP never rises, err stays 0. The only sign is
 * DATA[4] erase_loops == 0. Check it, and read the sector back.
 *
 * DATA @0x120100 (u32), 56 bytes:
 *   [0] magic 'SPIW'      [1] err          [2] SR1 before     [3] SR1 after
 *   [4] erase_loops       [5] prog_loops   [6] bytes          [7] faults
 *   [8] flash_addr        [9] end marker   [10] SR1 [11] SR2 while unprotected
 *   [12] SR1 [13] SR2 after the protection was restored
 *   "loops" count status polls, not time. Faults are bits: 1 the erase timed out,
 *   2 a program timed out, 4 the original protection is not back (whatever err says).
 *
 * err: 0 ok; 1 bad length or alignment; 2 address not in the whitelist (1 and 2: the
 *   flash was not touched); 3 erase timed out; 4 program timed out (3 and 4:
 *   the payload stops there, the sector is damaged, write it again); 5 protection still
 *   on after UNPR, nothing written; 6 original status registers not restored (a power
 *   cycle does it); 7 WEL or WIP stayed set after 0x04, nothing written; 0x10 dry run
 *   finished.
 */
#include "spi_cmd.h"

#define ARGS ((volatile uint32_t *)0x00120000u)
#define SRC  ((volatile uint8_t  *)0x00121000u)
#define DATA ((volatile uint32_t *)0x00120100u)
struct result { void *addr; unsigned size; };
#define RESULT ((volatile struct result *)0x00120010u)

#ifndef WIP_BOUND               /* the tests build a copy with a small bound */
#define WIP_BOUND   0x200000u   /* bounded RDSR polls; real erases took 4688..4934 */
#endif
#define FAULT_ERASE_TIMEOUT   1u
#define FAULT_PROGRAM_TIMEOUT 2u
#define FAULT_UNPROTECTED     4u
#define ALLOW_MAGIC 0x414C4C57u
#define UNPROT_MAGIC 0x554E5052u /* 'UNPR' */

/* Volatile status-register write: 0x04, 0x50, then 0x01 <SR1> <SR2>, never WREN (0x06). See the header.
 * Returns 0 and sends neither 0x50 nor 0x01 if WEL or WIP is still set after 0x04. */
static int wr_vsr(uint8_t sr1, uint8_t sr2)
{
    int timed_out;                /* not needed: every caller reads the registers back */
    spi_scramble(0);
    spi_cmd0(0x04u);              /* write disable: clears WEL */
    if (spi_read_sr(0x05u) & 0x03u) return 0;
    spi_cmd0(0x50u);
    spi_begin_cmd(0x01u);
    spi_tx_byte(sr1);
    spi_tx_byte(sr2);
    spi_end();
    spi_wait_wip(WIP_BOUND, &timed_out);
    return 1;
}

/* Put the original protection back, after waiting for an erase or program that timed out.
 * Returns 1 if the registers show it. */
static int restore_protection(uint8_t sr1, uint8_t sr2)
{
    int timed_out;
    spi_wait_wip(WIP_BOUND, &timed_out);
    (void)wr_vsr((uint8_t)(sr1 & 0xfcu), sr2);  /* refused: the registers below show it */
    DATA[12] = spi_read_sr(0x05u);
    DATA[13] = spi_read_sr(0x35u);
    return !((DATA[12] ^ sr1) & 0x7cu) && !((DATA[13] ^ sr2) & 0x40u);
}

/* Whitelist: LFI head/dir sector and the sectors holding the NEW_M.FNT index + Cyrillic glyph records. */
static int sector_allowed(uint32_t a)
{
    return a == 0x11000u || a == 0xE9000u || a == 0xEA000u || a == 0xEE000u;
}

static void tx_addr(uint32_t a)             /* 24-bit, MSB first (scrambler off) */
{
    spi_tx_byte((a >> 16) & 0xff);
    spi_tx_byte((a >> 8) & 0xff);
    spi_tx_byte(a & 0xff);
}

void *entry_main(void)
{
    uint32_t addr, len, bank, scr, dry, allow;
    uint32_t err = 0, faults = 0, prog_loops = 0, erase_loops = 0, bytes = 0, page, i;
    int to = 0;
    uint8_t sr_before = 0xff, sr_after = 0xff, sr1_o = 0xff, sr2_o = 0xff;
    int did_unprot = 0;

    wd();
    addr  = ARGS[0]; len = ARGS[1]; bank = ARGS[2];
    scr   = ARGS[3] ? 1u : 0u; dry = ARGS[4]; allow = ARGS[5];
    if (bank > 2) bank = 0;

    DATA[0] = 0x53504957u;        /* 'SPIW' */
    DATA[10] = DATA[11] = DATA[12] = DATA[13] = 0;

    /* --- guards: refuse with NO device access on violation --- */
    if (len != 4096u || (addr & 0xfffu)) { err = 1; goto done_noinit; }
    if (!sector_allowed(addr) && allow != ALLOW_MAGIC) {
        err = 2; goto done_noinit;
    }

    rom_spi_init();               /* func_1ab4 */
    rom_spi_pinmux((int)bank);    /* func_383c */
    spi_scramble(0);
    spi_cmd0(0xABu);              /* wake (read-only) */

    sr_before = spi_read_sr(0x05u);
    sr2_o = spi_read_sr(0x35u);
    sr1_o = sr_before;

    /* Optional volatile unprotect (only for whitelisted sectors, allow_any does not extend it).
     * 0x50 = "volatile status-register write enable": the new SR1/SR2 live in the chip's volatile copy
     * only (see the caveat in the header).
     * We clear SR1 BP/TB/SEC (bits 2..6) and SR2 CMP (bit 6), and restore the original bytes before exit. */
    if (!dry && ARGS[6] == UNPROT_MAGIC && sector_allowed(addr)) {
        if (!wr_vsr((uint8_t)(sr1_o & 0x80u), (uint8_t)(sr2_o & ~0x40u))) { err = 7; goto readsr; }
        did_unprot = 1;
        DATA[10] = spi_read_sr(0x05u);
        DATA[11] = spi_read_sr(0x35u);
        if ((DATA[10] & 0x7cu) || (DATA[11] & 0x40u)) { err = 5; goto readsr; }
    }

    if (!dry) {
        /* erase 4 KiB sector */
        spi_cmd0(0x06u);                      /* WREN */
        spi_scramble(0);
        spi_begin_cmd(0x20u); tx_addr(addr); spi_end();  /* sector erase */
        erase_loops = spi_wait_wip(WIP_BOUND, &to);
        if (to) { err = 3; faults |= FAULT_ERASE_TIMEOUT; goto readsr; }
    }

    /* The scrambler restarts at every command, but the reader descrambles each 512-B block as one
     * stream. So per 512-B block: page A = first 256 B (fresh state), page B = a 512-B transfer
     * (A's data then B's data, address of page B): the chip's 256-B page buffer wraps, keeps only the
     * last 256 B (B), and the scrambler state at that point is the correct continuation. */
    for (page = 0; page < 4096u; page += 512u) {
        uint32_t half, cnt;
        for (half = 0; half < 2u; half++) {
            uint32_t pa = addr + page + half * 256u;
            cnt = half ? 512u : 256u;
            if (!dry) {
                spi_cmd0(0x06u);              /* WREN */
                spi_scramble(0);
                spi_begin_cmd(0x02u);         /* page program */
                tx_addr(pa);
                spi_tx_scramble((int)scr);    /* data through TX scrambler (CTL 0x2000) */
                for (i = 0; i < cnt; i++) spi_tx_byte(SRC[page + i]);
                spi_tx_scramble(0);
                spi_scramble(0);
                spi_end();
                prog_loops += spi_wait_wip(WIP_BOUND, &to);
                if (to) { err = 4; faults |= FAULT_PROGRAM_TIMEOUT; goto readsr; }
            }
            bytes += 256u;
        }
    }

readsr:
    spi_scramble(0);
    if (did_unprot && !restore_protection(sr1_o, sr2_o)) {
        faults |= FAULT_UNPROTECTED;
        err = err ? err : 6;
    }
    sr_after = spi_read_sr(0x05u);
    if (dry && !err) err = 0x10u;             /* dry-run completed */

done_noinit:
    DATA[1] = err;
    DATA[2] = sr_before;
    DATA[3] = sr_after;
    DATA[4] = erase_loops;
    DATA[5] = prog_loops;
    DATA[6] = dry ? 0u : bytes;
    DATA[7] = faults;
    DATA[8] = addr;
    DATA[9] = 0x444e4544u;        /* 'DEND' */

    RESULT->addr = (void *)DATA;
    RESULT->size = 14 * 4;
    wd();
    return (void *)RESULT;
}
