# One instruction line, eight dependent adds per iteration.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 32
li a0, 0
1:
.rept 8
addi a0, a0, 1
.endr
addi t0, t0, -1
bnez t0, 1b
sd a0, 0(s0)
finish
