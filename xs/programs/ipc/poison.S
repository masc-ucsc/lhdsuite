.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
# A taken guard must squash faults and a younger signature overwrite.
# The second guard exercises the opposite path on alternate iterations.
li t0, 96
li a0, 0
li a1, 77
sd a1, 0(s0)
1:
andi t1, t0, 1
bnez t1, 2f
addi a0, a0, 1
beqz t1, 3f
sd zero, 0(s0)
.word 0xffffffff
2:
addi a0, a0, 2
bnez t1, 3f
ld a1, 0(zero)
ecall
3:
addi t0, t0, -1
bnez t0, 1b
sd a0, 8(s0)
finish
