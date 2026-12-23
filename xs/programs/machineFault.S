# The last eight bytes of SRAM are followed by an unmapped region.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 0x600
csrs mstatus, t0
li t1, 3064
add a1, s0, t1
li t2, 123
sd t2, (a1)
vsetivli zero, 4, e32, m1, tu, mu
vle32ff.v v2, (a1)
csrr t0, vl
sd t0, 0(s0)
csrr t0, vstart
sd t0, 8(s0)
addi a1, s0, 16
vse32.v v2, (a1)
finish
