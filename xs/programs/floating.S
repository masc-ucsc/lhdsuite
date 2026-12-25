# Exercise f0 as a destination, FMA, NaN boxing, the memory path and sticky flags.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x2000
csrs mstatus, t0
.endif
li t0, 3
fcvt.d.w f0, t0
fsd f0, 0(s0)
fld f1, 0(s0)
fmadd.d f2, f1, f1, f0
fcvt.w.d t1, f2, rtz
sd t1, 8(s0)
fcvt.s.d f3, f2
sd zero, 16(s0)
fsw f3, 16(s0)
flw f4, 16(s0)
fcvt.d.s f5, f4
fsd f5, 24(s0)
fmv.d.x f6, zero
fdiv.d f7, f1, f6
fclass.d t2, f7
sd t2, 32(s0)
fdiv.d f7, f6, f6
csrrw t2, fflags, zero
sd t2, 40(s0)
csrwi frm, 3
fsqrt.d f8, f0
fcvt.w.d t3, f8, dyn
sd t3, 48(s0)
csrr t3, fcsr
sd t3, 56(s0)
finish
