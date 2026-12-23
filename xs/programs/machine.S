# Inject a load access fault on element two, resume, then test an illegal instruction.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
addi t0, s0, -768
csrw mtvec, t0
li t0, 0x600
csrs mstatus, t0
li t0, 1
sd t0, 0(s0)
li t0, 3
sd t0, 8(s0)
vsetivli t0, 4, e32, m1, tu, mu
vle32.v v1, (s0)
addi t0, s0, 16
vse32.v v1, (t0)
.word 0xffffffff
csrr t1, vstart
sd t1, 64(s0)
finish
.org 256
handler:
csrr t0, mcause
li t1, 5
bne t0, t1, 1f
sd t0, 32(s0)
csrr t0, vstart
sd t0, 40(s0)
# The first lane must not be fetched again after mret.
li t0, 99
sd t0, 0(s0)
mret
1:
sd t0, 48(s0)
csrr t1, mtval
sd t1, 56(s0)
csrr t2, mepc
addi t2, t2, 4
csrw mepc, t2
mret
