# One register dependency and one backward conditional branch.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li a0, 0
li a1, 128
1:
addi a0, a0, 1
bne a0, a1, 1b
sd a0, 0(s0)
finish
