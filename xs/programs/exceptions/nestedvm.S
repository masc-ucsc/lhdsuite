.option norelax
.option norvc
# Exercise non-identity VS translation, guest translation of VS page-table
# reads, successful HLV/HSV, VS data accesses and both delegation levels.
auipc s1, 0
addi t0, s1, 384
csrw mtvec, t0
li t0, -1
csrw pmpaddr0, t0
li t0, 0x1f
csrw pmpcfg0, t0
lui t0, 4
add t0, s1, t0
lui t1, 8
add t1, s1, t1
# G leaf maps 2 GiB to 2 GiB, U=1. The supervisor leaves map both
# 1 GiB and 2 GiB to that GPA. All leaves are one GiB.
li t2, 0x200000df
sd t2, 16(t0)
addi t2, t2, -16
sd t2, 8(t1)
sd t2, 16(t1)
fence rw,rw
li t2, 1
slli t2, t2, 63
srli t0, t0, 12
or t0, t0, t2
csrw 0x680, t0
srli t1, t1, 12
or t1, t1, t2
csrw 0x280, t1
.word 0x62000073 # hfence.gvma
.word 0x22000073 # hfence.vvma
li t0, 0x100
csrs 0x600, t0
lui s0, 0x40006
li a0, 91
.word 0x6ea44073 # hsv.d a0, (s0)
li a0, 0
.word 0x6c044573 # hlv.d a0, (s0)
li t0, 91
bne a0, t0, fail
addi t0, s1, 320
csrw stvec, t0
addi t0, s1, 352
csrw 0x205, t0
li t0, 0x404
csrw medeleg, t0
li t0, 4
csrw 0x602, t0
# Execute through the non-identity mapping too.
lui t0, 0x40000
addi t0, t0, 256
csrw mepc, t0
li t0, 0x1800
csrc mstatus, t0
li t0, 1
slli t0, t0, 39
li t1, 0x800
or t0, t0, t1
csrs mstatus, t0
mret
.org 256
ld a1, 0(s0)
bne a1, a0, fail
addi a1, a1, 1
sd a1, 8(s0)
ld a2, 8(s0)
bne a1, a2, fail
.word 0xffffffff # delegated to VS
ecall # delegated to HS
ebreak
fail:
j fail
.org 320
csrr t3, sepc
addi t3, t3, 4
csrw sepc, t3
sret
.org 352
csrr t4, sepc
addi t4, t4, 4
csrw sepc, t4
sret
.org 384
j .
