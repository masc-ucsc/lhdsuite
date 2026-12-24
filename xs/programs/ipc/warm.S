# The first halfword forwards. All remaining bytes must come from memory.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
addi s1, s0, -128
li t0, 0x600
.ifdef USER
  nop
.else
  csrs mstatus, t0
.endif
vsetivli a0, 16, e8, m1, tu, mu
vmv.v.i v2, 3
li t1, -2
li t2, 0x123
ld t3, 0(s1)
fence rw, rw
sh t2, 0(s1)
vle8.v v4, (s1)
ld a1, 0(s1)
vse8.v v4, (s0)
sd a1, 16(s0)
finish
.org 896
.quad 0x1122334455667788, 0x8877665544332211
