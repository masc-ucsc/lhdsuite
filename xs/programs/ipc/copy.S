# Four source and four destination lines. Verify every word after the trap.
.option norvc
.option norelax
auipc s0, 0
addi a0, s0, 128
addi s0, s0, 1024
mv a1, s0
addi a2, a0, 256
1:
ld t0, 0(a0)
sd t0, 0(a1)
addi a0, a0, 8
addi a1, a1, 8
bne a0, a2, 1b
finish
.org 128
.set index, 1
.rept 32
.dword 0x0101010101010101 * index
.set index, index + 1
.endr
