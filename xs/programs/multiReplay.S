# Delay two store addresses behind divides. The speculative integer and
# FP loads must replay without losing the preceding cold loads or LMUL4.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x2600
csrs mstatus, t0
.endif
li t0, 99
li t1, 2
li t2, 3
fcvt.d.w f1, t2
fcvt.d.w f2, t1
sd zero, 0(s0)
fsd f2, 8(s0)
vsetivli zero, 8, e64, m4, tu, mu
fence rw, rw
ld s1, 0(s0)
fld f3, 8(s0)
add t3, s0, s1
slli t3, t3, 2
.rept 2
divu t3, t3, t1
.endr
ld s2, 256(s0)
fld f4, 320(s0)
ld s3, 384(s0)
fdiv.d f5, f1, f2
vmv.v.i v8, 7
vadd.vv v12, v8, v8
sd t0, 0(t3)
fsd f1, 8(t3)
ld a0, 0(s0)
fld f6, 8(s0)
vadd.vv v8, v12, v8
fadd.d f5, f5, f6
addi a0, a0, 1
add a0, a0, s2
add a0, a0, s3
fadd.d f5, f5, f4
.ifdef VIA_STORE
addi a1, s0, 32
.else
vmv.x.s a1, v8
.endif
sd a0, 16(s0)
fsd f5, 24(s0)
.ifdef VIA_STORE
vse64.v v8, (a1)
.else
sd a1, 32(s0)
.endif
# Distinguish 64-bit addition from ADDIW sign extension at INT32_MIN.
lui a2, 0x80000
addi a2, a2, -1
lui a3, 0x80000
addiw a3, a3, -1
sd a2, 40(s0)
sd a3, 48(s0)
finish
