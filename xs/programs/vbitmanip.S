# Zvbb unary, binary and widening operations at SEW 16. Include zero
# for counts and a rotate immediate with bit 5 set at SEW 64.
.option norelax
.option arch,+zvbb
auipc s0,0
addi s0,s0,1024
.ifndef USER
li t0,0x600
csrs mstatus,t0
.endif
li t0,0x87abfffe00000001
sd t0,192(s0)
addi a0,s0,192
vsetivli zero,4,e16,m1,tu,mu
vle16.v v8,(a0)
.macro save reg, off
addi a1,s0,\off
vse16.v \reg,(a1)
.endm
vbrev8.v v9,v8
save v9,0
vrev8.v v10,v8
save v10,8
vbrev.v v11,v8
save v11,16
vclz.v v12,v8
save v12,24
vctz.v v13,v8
save v13,32
vcpop.v v14,v8
save v14,40
vandn.vv v15,v8,v9
save v15,48
vrol.vv v16,v8,v14
save v16,56
vror.vi v17,v8,5
save v17,64
vwsll.vi v18,v8,9
addi a1,s0,72
vse32.v v18,(a1)
vsetivli zero,1,e64,m1,tu,mu
vror.vi v20,v8,41
addi a1,s0,88
vse64.v v20,(a1)
finish
