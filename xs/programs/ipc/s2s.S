# Copy 16 bytes through a dependent load on the same line.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
addi s1, s0, 64
li t1, -2
li t2, 0x123
sd t1, 0(s1)
sd t2, 8(s1)
ld a1, 0(s1)
ld a2, 8(s1)
sd a1, 0(s0)
sd a2, 8(s0)
finish
