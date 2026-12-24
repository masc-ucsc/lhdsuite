# Twelve levels exercise repeated return addresses beyond the 3-bit counter.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li a0, 0
li a1, 4
addi sp, s0, 512
1:
li a2, 12
jal ra, descend
addi a1, a1, -1
bnez a1, 1b
sd a0, 0(s0)
finish
descend:
addi sp, sp, -8
sd ra, 0(sp)
addi a2, a2, -1
beqz a2, 2f
jal ra, descend
2:
addi a0, a0, 1
ld ra, 0(sp)
addi sp, sp, 8
ret
