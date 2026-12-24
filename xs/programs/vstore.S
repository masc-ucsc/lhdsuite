# Preserve guard bytes, prestart lanes and masked elements. Cross both a
# 16-byte store-data boundary and a cache line with nonzero vstart.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
  li t0, 0x600
  csrs mstatus, t0
.endif
li t0, -1
.rept 11
  sd t0, 0(s0)
  addi s0, s0, 8
.endr
addi s0, s0, -88

vsetivli zero, 24, e8, m2, tu, mu
vid.v v2
vand.vi v4, v2, 1
vmseq.vi v0, v4, 1
addi a0, s0, 55
csrwi vstart, 3
vse8.v v2, (a0), v0.t

vsetivli zero, 11, e16, m2, tu, mu
vid.v v6
addi a0, s0, 6
csrwi vstart, 2
vse16.v v6, (a0)
finish
