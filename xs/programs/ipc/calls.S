# Two callers share a leaf. Each return alternates between two targets.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li a0, 0
.ifndef CALL_PAIRS
.set CALL_PAIRS, 12
.endif
li a1, CALL_PAIRS
1:
jal ra, leaf
addi a0, a0, 1
jal ra, leaf
addi a0, a0, 2
addi a1, a1, -1
bnez a1, 1b
sd a0, 0(s0)
finish
leaf:
addi a0, a0, 4
ret
