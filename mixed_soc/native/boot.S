// Runs from reset on both RV32 Rocket and RV64 BOOM. DRAM starts zeroed.
.section .text
.option norvc
.global _start
_start:
    csrr s0, mhartid
    li s1, 1
    slli s1, s1, 31            // zero-extended 0x80000000 at either XLEN
    li t0, 12
    bne s0, t0, arrive
    li t0, 0x18000              // enable custom extension state
    csrs mstatus, t0
    .insn r 0x7b, 6, 126, t1, zero, zero  // Gemmini counter read, xd + xs1
    // A dependency on the RoCC response precedes this hart's arrival.
    andi t1, t1, 0
    add s1, s1, t1
arrive:
    li t0, 1
    amoadd.w.aqrl zero, t0, (s1)
    li t0, 16
barrier:
    lw t1, 0(s1)
    bne t0, t1, barrier
    // Each hart fetches a different cache line after all sixteen arrived.
    slli t0, s0, 6
    add t0, t0, s1
    lw t1, 1024(t0)
park:
    j park
