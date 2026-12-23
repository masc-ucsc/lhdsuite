# Two registers of e32 lanes at VLEN=128. Odd elements keep their old values.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 0x600
.ifdef USER
  nop
.else
  csrs mstatus, t0
.endif
vsetivli a0, 8, e32, m2, tu, mu
vid.v v2
vand.vi v4, v2, 1
vmseq.vi v0, v4, 0
vmv.v.i v6, -1
vadd.vi v6, v2, 5, v0.t
vse32.v v6, (s0)
vle32.v v8, (s0)
vadd.vv v10, v8, v2
li t0, 3
vmul.vx v12, v10, t0
vmv.s.x v14, zero
vredsum.vs v14, v12, v14
vmv.x.s a1, v14
sd a1, 32(s0)
csrr a2, vl
sd a2, 40(s0)
csrr a3, vlenb
sd a3, 48(s0)
finish
