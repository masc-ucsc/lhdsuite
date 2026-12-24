# Two independent 16-byte boundaries and a line crossing. The masked load
# must preserve its old first two bytes and every odd byte.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
addi s1, s0, 120
vsetivli zero, 16, e8, m1, tu, mu
vid.v v2
vand.vi v3, v2, 1
vmseq.vi v0, v3, 0
vmv.v.i v4, -1
sd zero, 0(s1)
sd zero, 8(s1)
vse8.v v2, (s1), v0.t
csrwi vstart, 2
vle8.v v4, (s1), v0.t
vle8.v v5, (s1)
vse8.v v4, (s0)
addi t0, s0, 16
vse8.v v5, (t0)
finish
