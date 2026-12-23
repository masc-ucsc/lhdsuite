# AVL=0 in vsetivli is a literal even with rd=x0 and a new VLMAX.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 8, e8, m1, tu, mu
vsetivli zero, 0, e64, m1, tu, mu
csrr a0, vl
csrr a1, vtype
sd a0, 0(s0)
sd a1, 8(s0)
li t1, 24
li t2, 2
vsetvl t0, t2, t1
sd t0, 16(s0)
li a1, -501
vmv.v.x v2, a1
vid.v v4
vadd.vv v6, v2, v4
addi a2, s0, 24
vse64.v v6, (a2)
# Reserved LMUL must set vill and clear vl. A valid vset restores use.
li t1, 4
vsetvl t0, t2, t1
csrr t3, vtype
sd t0, 40(s0)
sd t3, 48(s0)
vsetivli t0, 4, e16, m1, tu, mu
sd t0, 56(s0)
finish
