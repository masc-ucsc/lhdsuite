.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
# Sixteen independent chains. The loop runs for several ROB wraps.
li t0, 64
li a0, 0
li a1, 0
li a2, 0
li a3, 0
li a4, 0
li a5, 0
li a6, 0
li a7, 0
li s1, 0
li s2, 0
li s3, 0
li s4, 0
li s5, 0
li s6, 0
li s7, 0
li s8, 0
1:
.rept 4
addi a0, a0, 1
addi a1, a1, 2
addi a2, a2, 3
addi a3, a3, 4
addi a4, a4, 5
addi a5, a5, 6
addi a6, a6, 7
addi a7, a7, 8
addi s1, s1, 9
addi s2, s2, 10
addi s3, s3, 11
addi s4, s4, 12
addi s5, s5, 13
addi s6, s6, 14
addi s7, s7, 15
addi s8, s8, 16
.endr
addi t0, t0, -1
bnez t0, 1b
sd a0, 0(s0)
sd a1, 8(s0)
sd a2, 16(s0)
sd a3, 24(s0)
sd a4, 32(s0)
sd a5, 40(s0)
sd a6, 48(s0)
sd a7, 56(s0)
sd s1, 64(s0)
sd s2, 72(s0)
sd s3, 80(s0)
sd s4, 88(s0)
sd s5, 96(s0)
sd s6, 104(s0)
sd s7, 112(s0)
sd s8, 120(s0)
finish
