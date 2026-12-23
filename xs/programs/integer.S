# Signature starts at reset + 1024. Fetches include straddling instructions.
.option norelax
.option rvc
auipc s0, 0
addi s0, s0, 1024
li t0, 10
li t1, 0
1:
add t1, t1, t0
addi t0, t0, -1
bnez t0, 1b
sd t1, 0(s0)
li t2, -7
mul t3, t2, t1
div t4, t3, t1
rem t5, t3, t0
sd t4, 8(s0)
sd t5, 16(s0)
divuw a0, t3, zero
sd a0, 24(s0)
lbu a1, 8(s0)
lb a2, 8(s0)
subw a3, a1, a2
sd a3, 32(s0)
jal ra, 2f
sd a4, 40(s0)
finish
2:
slliw a4, a3, 3
ret
