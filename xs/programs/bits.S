# Mixed word and full-width bit manipulation. Leave the upper half nonzero.
.option norelax
.option arch, +zba, +zbb, +zbs, +zbc
auipc s0, 0
addi s0, s0, 1024
li a0, 0x8000000000018080
li a1, 7
sh3add.uw a2, a0, a1
sd a2, 0(s0)
rorw a2, a0, a1
sd a2, 8(s0)
bexti a2, a0, 63
sd a2, 16(s0)
clzw a2, a0
sd a2, 24(s0)
cpop a2, a0
sd a2, 32(s0)
orc.b a2, a0
sd a2, 40(s0)
min a2, a0, a1
sd a2, 48(s0)
clmulr a2, a0, a1
sd a2, 56(s0)
finish
