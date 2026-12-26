.option norelax
.option norvc
.ifndef REPLAY_RUNS
.set REPLAY_RUNS, 1
.endif
.rept REPLAY_RUNS
auipc s0, 0
addi s0, s0, 1024
li t0, 1
.ifdef TRAIN
# Keep every iteration speculative even with a hot instruction line.
.set LONG, 1
li s1, 4
repeat_pair:
.endif
sd t0, 0(s0)
li t1, 99
# An older store waits for the division. The younger load has a ready
# base. Its consumer must see 99 after memory-order recovery.
.ifdef LONG
# Divide by one uses the SRT shortcut. Keep the address unresolved
# through the stalled load by forcing a multi-iteration quotient.
slli t3, s0, 4
li t2, 2
.rept 4
divu t3, t3, t2
.endr
.else
divu t3, s0, t0
.endif
sd t1, 0(t3)
ld t4, 0(s0)
addi t5, t4, 1
sd t5, 8(s0)
.ifdef TRAIN
addi s1, s1, -1
bnez s1, repeat_pair
.endif
# Hold retirement while three overlapping stores forward different bytes.
divu t3, s0, t0
sd zero, 16(s0)
li a0, 0x1234
sh a0, 18(s0)
li a1, -1
sb a1, 19(s0)
lw a2, 16(s0)
sd a2, 24(s0)
.endr
finish
