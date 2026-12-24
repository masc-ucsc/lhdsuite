# Isolate signed vector division from index and scalar inputs.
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
vsetivli a0, 8, e8, m1, tu, mu
vmv.v.i v2, -12
vmv.v.i v3, 3
vdiv.vv v4, v2, v3
vse8.v v4, (s0)
finish
