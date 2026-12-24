# Copy 16 bytes through a dependent load on the same line.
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
ld a1, 0(s1)
ld a2, 8(s1)
sd a1, 0(s0)
sd a2, 8(s0)
finish
