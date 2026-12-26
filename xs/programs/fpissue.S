# Four independent chains, same-group WAW/RAW, both dividers, and a
# wrong-path invalid operation. Force the free list to wrap repeatedly.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x2000
csrs mstatus, t0
.endif
li t0, 1
li t1, 2
li t2, 3
li t3, 4
fcvt.d.w f0, t0
fcvt.d.w f1, t1
fcvt.d.w f2, t2
fcvt.d.w f3, t3
fmv.d.x f4, zero
li s1, 36
1:
fadd.d f0, f0, f1
fmul.d f5, f1, f2
fmadd.d f6, f2, f3, f0
fadd.d f7, f3, f1
fsub.d f0, f0, f1
fmadd.d f8, f0, f5, f6
fmadd.d f9, f7, f1, f8
addi s1, s1, -1
bnez s1, 1b
fcvt.w.d t0, f9, rtz
bnez t0, 2f
fdiv.d f0, f4, f4
2:
fdiv.d f10, f9, f2
fsqrt.d f11, f9
fadd.d f12, f10, f11
feq.d t1, f0, f0
add t1, t1, t0
fsd f0, 0(s0)
fsd f9, 8(s0)
fsd f10, 16(s0)
fsd f11, 24(s0)
fsd f12, 32(s0)
sd t1, 40(s0)
csrrw t2, fflags, zero
sd t2, 48(s0)
finish
