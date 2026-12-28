# Each 32-bit element starts two bytes into an aligned word.
# The first element straddles two lines. Read four, then only
# the odd elements, keeping the initialized even elements.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
addi a0, s0, 62
vsetivli zero, 4, e32, m1, tu, mu
vid.v v1
vadd.vi v1, v1, 1
vse32.v v1, (a0)
fence rw,rw
vle32.v v2, (a0)
vadd.vv v3, v2, v2
vse32.v v3, (s0)
vand.vi v4, v1, 1
vmseq.vi v0, v4, 0
vmv.v.i v2, 9
vle32.v v2, (a0), v0.t
vadd.vv v3, v2, v2
addi a1, s0, 16
vse32.v v3, (a1)
finish
