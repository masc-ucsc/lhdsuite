# Compare into v0 and consume the mask in a dependent add.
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
vid.v v2
vand.vi v3, v2, 1
vmseq.vi v0, v3, 0
vmv.v.i v4, -1
vadd.vi v4, v2, 5, v0.t
vse8.v v4, (s0)
finish
