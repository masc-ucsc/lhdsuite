# Traverse 20 halfwords using VLEN-dependent chunks and a final short group.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
mv t1, s0
li t2, 20
li t3, -12
1:
vsetvli t0, t2, e16, mf2, tu, mu
vid.v v2
vadd.vx v4, v2, t3
vsll.vi v6, v4, 2
vsra.vi v8, v6, 1
vse16.v v8, (t1)
add t3, t3, t0
sub t2, t2, t0
slli t0, t0, 1
add t1, t1, t0
bnez t2, 1b
# Gather every other halfword via a byte stride.
vsetivli t0, 4, e16, m1, tu, mu
li t4, 4
vlse16.v v10, (s0), t4
vse16.v v10, (t1)
# Changing element width between load and computation changes EMUL.
vsetivli t0, 8, e8, m1, tu, mu
vle16.v v12, (s0)
addi t1, t1, 8
vse16.v v12, (t1)
finish
