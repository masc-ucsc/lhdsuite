# Three m2 groups start at v2, v4 and v6. Traverse the tuples backwards,
# scatter the last two components and gather their second field.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 4, e32, m2, tu, mu
vid.v v2
vadd.vi v4, v2, 5
vadd.vi v6, v2, 10
vsseg3e32.v v2, (s0)
addi t0, s0, 36
li t1, -12
vlsseg3e32.v v10, (t0), t1
vsll.vi v8, v2, 3
addi t0, s0, 48
vsoxseg2ei32.v v12, (t0), v8
vluxseg2ei32.v v20, (t0), v8
addi t0, s0, 80
vse32.v v22, (t0)
finish
