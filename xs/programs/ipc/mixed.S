# A younger scalar halfword replaces two bytes of the vector store.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
addi s1, s0, 64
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
vse8.v v2, (s1)
sh t2, 6(s1)
vle8.v v4, (s1)
ld a1, 0(s1)
vse8.v v4, (s0)
sd a1, 16(s0)
finish
