# Exercise EX1 saturation, mask filtering, sticky state and VXRM.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 0x600
.ifdef USER
  nop
.else
  csrs mstatus, t0
.endif
vsetivli zero, 8, e8, m1, tu, mu
csrw vcsr, zero
vid.v v1
li t0, 124
vmv.v.x v2, t0
vmsltu.vi v0, v1, 4
vmv.v.i v3, 0
vsadd.vv v3, v2, v1, v0.t
vse8.v v3, (s0)
csrr t2, vxsat
sd t2, 8(s0)
vsadd.vv v4, v2, v1
addi t1, s0, 16
vse8.v v4, (t1)
vmax.vv v5, v1, v2
csrr t2, vxsat
sd t2, 24(s0)
csrw vxsat, zero
li t0, 3
vssubu.vx v6, v1, t0
addi t1, s0, 32
vse8.v v6, (t1)
csrwi vxrm, 1
csrr t2, vcsr
sd t2, 40(s0)
vaaddu.vx v7, v1, zero
addi t1, s0, 48
vse8.v v7, (t1)
csrwi vxrm, 3
vaadd.vx v8, v1, zero
addi t1, s0, 56
vse8.v v8, (t1)
vminu.vx v9, v1, t0
addi t1, s0, 64
vse8.v v9, (t1)
# Only the first register of an LMUL=2 group clips at VLEN=128.
li t0, 32
vsetvli zero, t0, e8, m2, tu, mu
vid.v v12
li t0, 1
csrw vxsat, zero
vssubu.vx v14, v12, t0
csrr t2, vxsat
sd t2, 72(s0)
csrw vxsat, zero
csrwi vstart, 1
vssubu.vx v14, v12, t0
csrr t2, vxsat
sd t2, 80(s0)
vsetivli zero, 0, e8, m2, tu, mu
vssubu.vx v14, v12, t0
csrr t2, vxsat
sd t2, 88(s0)
finish
