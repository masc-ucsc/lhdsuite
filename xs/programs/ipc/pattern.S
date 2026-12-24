# A repeating 8-bit outcome pattern and a second branch in the same line.
# The loop increments a0 once per set bit and once per iteration.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 96
li t1, 0xd3
li a0, 0
1:
andi t2, t1, 1
beqz t2, 2f
addi a0, a0, 1
2:
srli t1, t1, 1
slli t2, t2, 7
or t1, t1, t2
addi a0, a0, 1
addi t0, t0, -1
bnez t0, 1b
sd a0, 0(s0)
finish
