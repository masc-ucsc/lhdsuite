# Eight bytes, selected by an alternating mask.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 8, e8, m1, tu, mu
vid.v v2
vand.vi v3, v2, 1
vmseq.vi v1, v3, 1
vcpop.m t0, v1
vfirst.m t1, v1
sd t0, 0(s0)
sd t1, 8(s0)
viota.m v4, v1
addi a0, s0, 16
vse8.v v4, (a0)
vmv.v.i v5, -1
vcompress.vm v5, v2, v1
addi a0, a0, 8
vse8.v v5, (a0)
li t0, 127
vslide1up.vx v6, v2, t0
addi a0, a0, 8
vse8.v v6, (a0)
vslide1down.vx v6, v6, t0
addi a0, a0, 8
vse8.v v6, (a0)
vrsub.vi v7, v2, 7
vrgather.vv v8, v6, v7
addi a0, a0, 8
vse8.v v8, (a0)
vrgather.vi v8, v6, 3
addi a0, a0, 8
vse8.v v8, (a0)
vmsif.m v9, v1
vcpop.m t2, v9
sd t2, 64(s0)
vsetivli zero, 0, e8, m1, tu, mu
vfirst.m t0, v1
sd t0, 72(s0)
finish
