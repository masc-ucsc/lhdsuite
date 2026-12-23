# Hand off two disjoint arrays to an unmodified C function compiled at -O3.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
mv a0, s0
addi a1, s0, 128
li a2, 19
li a3, 13
li t0, 0
mv t1, a0
mv t2, a1
1:
sw t0, (t1)
addi t0, t0, 1
sw t0, (t2)
addi t1, t1, 4
addi t2, t2, 4
bne t0, a2, 1b
sw zero, (t1)
call kernel
finish
