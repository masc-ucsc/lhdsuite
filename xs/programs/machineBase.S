# Disabled M, A, C and vector operations must trap before changing state.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
addi t0, s0, -768
csrw mtvec, t0
csrr t0, misa
sd t0, 0(s0)
li s1, 0
li s2, 41
mul s2, s2, s2
vsetivli s2, 4, e16, m1, tu, mu
.word 0x00010001
lr.d s2, (s0)
sd s1, 8(s0)
sd s2, 16(s0)
finish
.org 256
csrr t1, mcause
addi t2, zero, 2
bne t1, t2, 1f
addi s1, s1, 1
csrr t0, mepc
addi t0, t0, 4
csrw mepc, t0
mret
1:
j 1b
