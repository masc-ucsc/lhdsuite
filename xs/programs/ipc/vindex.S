# Isolate vid.v from the multi-register and masked portions of vector.S.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 0x600
.ifdef USER
  nop
.else
  csrs mstatus, t0
.endif
vsetivli a0, 8, e8, m1, ta, ma
vid.v v2
vse8.v v2, (s0)
finish
