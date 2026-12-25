.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
# Two distinct data-dependent branches per iteration, plus the back edge.
li t0, 160
li t1, 37
li a0, 0
li a1, 0
1:
slliw t2, t1, 13
xor t1, t1, t2
srliw t2, t1, 17
xor t1, t1, t2
slliw t2, t1, 5
xor t1, t1, t2
andi t2, t1, 1
beqz t2, 2f
addi a0, a0, 1
2:
bgez t1, 3f
addi a1, a1, 1
3:
addi t0, t0, -1
bnez t0, 1b
sd a0, 0(s0)
sd a1, 8(s0)
sd t1, 16(s0)
finish
