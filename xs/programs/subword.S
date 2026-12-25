# Signed subword comparisons, untouched lanes and the third CAS operand.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li a0, 0x01234567812380ff
sd a0, 0(s0)
li a1, 2
.insn r 0x2f, 0, 0x00, a2, s0, a1  # amoadd.b
sd a2, 8(s0)
addi t0, s0, 2
.insn r 0x2f, 1, 0x40, a2, t0, a1  # amomin.h
sd a2, 16(s0)
.insn r 0x2f, 1, 0x60, a2, t0, a1  # amominu.h
sd a2, 24(s0)
li a2, 0x28001
li a1, 25
.insn r 0x2f, 2, 0x14, a2, s0, a1  # amocas.w succeeds
sd a2, 32(s0)
li a1, -1
.insn r 0x2f, 2, 0x14, a2, s0, a1  # amocas.w fails
sd a2, 40(s0)
ld a2, 0(s0)
.insn r 0x2f, 3, 0x14, a2, s0, a1  # amocas.d after load
sd a2, 48(s0)
li a2, 255
li a1, 0x1234
.insn r 0x2f, 0, 0x14, a2, s0, a1  # amocas.b
sd a2, 56(s0)
finish
