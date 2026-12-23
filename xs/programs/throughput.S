# More allocations than the physical file and ROB. Independent ALU chains
# can issue while the multiply waits on the older divide.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li a0, 0
li a1, 0
li a2, 0
li a3, 0
li a4, 0
li a5, 0
li a6, 0
li a7, 0
li t0, 8
li t1, 4080
li t2, 17
div t3, t1, t2
mul t4, t3, t2
1:
.rept 6
addi a0, a0, 1
addi a1, a1, 2
addi a2, a2, 3
addi a3, a3, 4
addi a4, a4, 5
addi a5, a5, 6
addi a6, a6, 7
addi a7, a7, 8
.endr
addi t0, t0, -1
bnez t0, 1b
sd t4, 0(s0)
beq t1, t4, 2f
sd zero, 0(s0)
2:
sd a0, 8(s0)
sd a1, 16(s0)
sd a2, 24(s0)
sd a3, 32(s0)
sd a4, 40(s0)
sd a5, 48(s0)
sd a6, 56(s0)
sd a7, 64(s0)
finish
