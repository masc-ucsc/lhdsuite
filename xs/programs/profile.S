# Zfh, Zfa, Zicond and both MOP families, including dependencies on rd.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x2000
csrs mstatus, t0
.word 0x18000073  # sfence.w.inval
.word 0x16000073  # sinval.vma
.word 0x18100073  # sfence.inval.ir
.endif
.word 0xf4180053  # fli.h f0, 1.0
.word 0x040000d3  # fadd.h f1, f0, f0
fsd f1, 0(s0)
sd zero, 8(s0)
.insn s 0x27, 1, f1, 8(s0)
.insn i 0x07, 1, f2, s0, 8
fsd f2, 16(s0)
li a0, 35
li a1, 4
.insn r 0x33, 5, 7, a2, a0, a1  # czero.eqz
sd a2, 24(s0)
.insn r 0x33, 7, 7, a2, a0, a1  # czero.nez
sd a2, 32(s0)
.insn r 0x73, 4, 0x40, a0, a1, t3  # mop.r.0
sd a0, 40(s0)
.insn r 0x73, 4, 0x41, a1, a0, a2  # mop.rr.0
sd a1, 48(s0)
finish
