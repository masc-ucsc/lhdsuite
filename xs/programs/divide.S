.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
# Include divide by zero, signed overflow, masks and negative operands.
vsetivli zero, 8, e8, m1, tu, mu
vid.v v2
vadd.vi v3, v2, -3
li t0, -128
vmv.v.x v4, t0
vdiv.vv v5, v4, v3
vse8.v v5, (s0)
vrem.vv v6, v4, v3
addi a0, s0, 8
vse8.v v6, (a0)
vmseq.vi v0, v3, 0
li t1, 3
vdivu.vx v7, v4, t1
addi a0, a0, 8
vse8.v v7, (a0)
vremu.vx v7, v4, t1, v0.t
addi a0, a0, 8
vse8.v v7, (a0)
li t2, 0x8000000000000000
li t3, -1
div t4, t2, t3
sd t4, 32(s0)
divw t4, t0, t1
sd t4, 40(s0)
finish
