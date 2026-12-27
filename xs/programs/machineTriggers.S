# Trigger an instruction, a store and a load. Each trap skips the
# instruction, and the handler records cause and tval before disabling it.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
addi s1, s0, 8
li t1, 7
sd t1, 0(s0)
la t0, handler
csrw mtvec, t0
li t0, 1
csrw 0x7a0, t0
li t0, 4
csrw 0x7a0, t0
csrr t0, 0x7a0
sd t0, 56(s0)
la t0, matched
csrw 0x7a2, t0
li t0, 0x6000000000000044
csrw 0x7a1, t0
matched:
addi t1, t1, 8
csrw 0x7a2, s0
li t0, 0x6000000000000042
csrw 0x7a1, t0
sd zero, (s0)
li t0, 0x6000000000000041
csrw 0x7a1, t0
li t1, 13
ld t1, (s0)
sd t1, 64(s0)
# A byte inside element two of a unit-stride store fires before
# the element is written. Record vstart and retry after disabling it.
li t0, 0x600
csrs mstatus, t0
vsetivli zero, 4, e32, m1, tu, mu
vid.v v1
addi s1, s0, 72
addi a0, s0, 96
addi t0, a0, 10
csrw 0x7a2, t0
li t0, 0x6000000000000042
csrw 0x7a1, t0
vse32.v v1, (a0)
finish
handler:
csrw 0x7a1, zero
csrr t2, mepc
csrr t3, mcause
csrr t4, mtval
sd t3, 0(s1)
sd t4, 8(s1)
addi t5, s0, 72
bne t5, s1, 1f
csrr t5, vstart
sd t5, 16(s1)
mret
1:
addi s1, s1, 16
addi t2, t2, 4
csrw mepc, t2
mret
