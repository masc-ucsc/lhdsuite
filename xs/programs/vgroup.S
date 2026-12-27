# Reuse physical destinations across changing LMUL and a taken branch.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 16, e64, m8, tu, mu
vmv.v.i v8, 3
vmv.v.i v16, 7
vadd.vv v8, v8, v16
li t0, 9
li t1, 3
div t2, t0, t1
bnez t2, 1f
vmv.v.i v8, -1
1:
vadd.vi v8, v8, -1
vsetivli zero, 8, e64, m4, tu, mu
vadd.vi v8, v8, 5
vsetivli zero, 4, e64, m2, tu, mu
vsub.vv v8, v8, v16
vsetivli zero, 16, e64, m8, tu, mu
vse64.v v8, (s0)
finish
