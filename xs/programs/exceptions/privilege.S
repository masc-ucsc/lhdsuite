# Direct M-mode handler advances exactly one 32-bit instruction per trap.
# After the common prefix, probe guest translation and VS interception.
.option norelax
.option norvc
auipc s0, 0
addi t0, s0, 256
csrw mtvec, t0
.word 0xffffffff
csrw mhartid, zero
ecall
ld a0, 0(zero)
sd zero, -8(zero)
# Read HSTATUS before setting up guest physical memory.
csrr t0, 0x600
li t0, -1
csrw pmpaddr0, t0
li t0, 0x1f
csrw pmpcfg0, t0
# Root index 2 of an Sv39x4 guest page table for GPA 0x80000000.
lui t1, 4
add t1, t1, s0
sd zero, 16(t1)
fence rw,rw
srli t1, t1, 12
li t0, 1
slli t0, t0, 63
or t0, t0, t1
csrw 0x680, t0
.word 0x62000073 # hfence.gvma
.word 0x6c044573 # hlv.d a0, (s0)
.word 0x6ea44073 # hsv.d a0, (s0)
csrw 0x680, zero
.word 0x62000073 # hfence.gvma

# hstatus.VTSR and VTVM. Enter VS using mstatus.MPV and MPP=S.
li t0, 0x500000
csrs 0x600, t0
addi t0, s0, 192
csrw mepc, t0
li t0, 0x1800
csrc mstatus, t0
li t0, 1
slli t0, t0, 39
li t1, 0x800
or t0, t0, t1
csrs mstatus, t0
mret
.org 192
csrr t0, 0x600
csrr t0, mstatus
csrr t0, satp
sfence.vma
sret
ecall
ebreak

.org 256
csrr t3, mcause
li t4, 3
beq t3, t4, 1f
csrr t3, mepc
addi t3, t3, 4
csrw mepc, t3
mret
1:
j 1b
