# Same instruction stream and dependency chain as conflict, one hot line.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 8
li a0, 0
li t1, 0
1:
.irp page, 5,5,5,5,5
lui a1, \page
add t1, s0, t1
add t1, t1, a1
ld t1, 0(t1)
add a0, a0, t1
addi a0, a0, 1
.endr
addi t0, t0, -1
bnez t0, 1b
sd a0, 0(s0)
finish
