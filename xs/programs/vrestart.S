# Unsigned five-bit shift amounts at SEW=64 and legal in-place
# narrowing and widening. Restart scalar inserts below and at VL.
.option norelax
auipc s0,0
addi s0,s0,1024
.ifndef USER
li t0,0x6600
csrs mstatus,t0
.endif
vsetivli zero,2,e64,m1,tu,mu
li t0,0xfedcba9876543210
li t1,0x1122334455667788
sd t0,192(s0)
sd t1,200(s0)
addi a0,s0,192
vle64.v v8,(a0)
vsll.vi v10,v8,16
vsrl.vi v11,v8,23
vsra.vi v12,v8,31
.macro save reg, off
addi a1,s0,\off
vse64.v \reg,(a1)
.endm
save v10,0
save v11,16
save v12,32
fmv.d.x ft0,t1
csrrwi zero,vstart,1
vfmv.s.f v8,ft0
save v8,48
csrrwi zero,vstart,1
vmv.s.x v8,t0
save v8,80
csrrwi zero,vstart,2
vmv.s.x v8,t1
save v8,96
vsetivli zero,4,e32,m1,tu,mu
vle32.v v13,(a0)
vwadd.vv v12,v13,v13
vnsra.wi v12,v12,2
addi a1,s0,64
vse32.v v12,(a1)
finish
