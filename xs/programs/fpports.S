# One integer store, two FP stores and mixed integer/FP consumers.
# A load targeting f0 must keep its tag when a younger writer renames f0.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x2000
csrs mstatus, t0
.endif
li t0, 3
li t1, 5
fcvt.d.w f0, t0
fcvt.d.w f1, t1
fcvt.s.w f2, t1
sd zero, 0(s0)
fsw f2, 4(s0)
fsd f0, 8(s0)
fsd f1, 16(s0)
flw f3, 4(s0)
fld f0, 16(s0)
fld f5, 8(s0)
fadd.d f6, f0, f5
fmadd.d f0, f6, f5, f1
fcvt.d.s f4, f3
fld f7, 16(s0)
fmul.d f8, f4, f7
fsd f6, 24(s0)
fsd f0, 32(s0)
fsd f8, 40(s0)
ld t3, 32(s0)
sd t3, 48(s0)
fmv.x.d t4, f3
sd t4, 56(s0)
finish
