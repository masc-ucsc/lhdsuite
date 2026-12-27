# A long dependence chain, independent writes to v2 and a wrong-path
# clobber. Each pass reuses logical destinations and the small free list.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 16, e8, m1, tu, mu
.ifdef UNIFORM
vmv.v.i v1, 0
.else
vid.v v1
.endif
vmv.v.i v2, 1
li t0, 6
1:
vadd.vi v1, v1, 1
vadd.vi v2, v2, 2
vadd.vv v3, v1, v2
vsub.vv v4, v3, v1
addi t0, t0, -1
bnez t0, 1b
li t1, 111
li t2, 3
div t3, t1, t2
bnez t3, 2f
vmv.v.i v1, -2
vmv.v.i v2, -3
vadd.vv v3, v1, v2
2:
vse8.v v1, (s0)
addi t4, s0, 16
vse8.v v2, (t4)
addi t4, s0, 32
vse8.v v3, (t4)
addi t4, s0, 48
vse8.v v4, (t4)
finish
