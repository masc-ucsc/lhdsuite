# Each cold load has a different kind of dependent. Use a second pass
# to cover the hit path. The constants are in distinct cache lines.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x2000
csrs mstatus, t0
.endif
li s1, 2
li s2, 7
fcvt.d.w f1, s2
loop:
ld a0, -512(s0)
addi a1, a0, 9
sd a1, 0(s0)
ld a2, -448(s0)
bne a2, s2, fail
ld a3, -384(s0)
ld a4, 0(a3)
sd a4, 8(s0)
ld a5, -320(s0)
sd s2, 0(a5)
ld a6, -256(s0)
sd a6, 24(s0)
fld f0, -192(s0)
fadd.d f2, f0, f1
fsd f2, 32(s0)
fld f3, -128(s0)
fmadd.d f4, f1, f1, f3
fsd f4, 40(s0)
fld f5, -64(s0)
fsd f5, 48(s0)
addi s1, s1, -1
bnez s1, loop
finish
fail:
sd zero, 0(s0)
finish
.org 512
.quad 13
.org 576
.quad 7
.org 640
.quad 0x80000200
.org 704
.quad 0x80000410
.org 768
.quad 0x1234
.org 832
.double 1.0
.org 896
.double 2.0
.org 960
.double 3.0
