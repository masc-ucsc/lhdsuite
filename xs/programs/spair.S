# Multiple store widths and repeated destinations in one aligned sector.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li a0, -1
li a1, 0x321
li a2, 0x7c
li a3, 0x345
sd a0, 0(s0)
sd a0, 8(s0)
sh a1, 2(s0)
sb a2, 3(s0)
sw a3, 12(s0)
sh a1, 10(s0)
ld t1, 0(s0)
ld t2, 8(s0)
sd t1, 16(s0)
sd t2, 24(s0)
finish
