# Carry-in is data, including at masked-off positions. Write mask and
# integer destinations, then check fixed-point rounding and vxsat.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero,2,e64,m1,tu,mu
li t0,0x807ffffeff010000
sd t0,192(s0)
addi t0,s0,192
sd zero,8(t0)
vle64.v v8,(t0)
li t1,-1
sd t1,16(t0)
sd t1,24(t0)
li t1,0xa5
sd t1,32(t0)
sd zero,40(t0)
addi t0,t0,16
vle64.v v9,(t0)
addi t0,t0,16
vle64.v v0,(t0)
vsetivli zero,8,e8,m1,tu,mu
vadc.vvm v10,v8,v9,v0
vmadc.vim v11,v8,1,v0
vsbc.vxm v12,v8,t1,v0
vmsbc.vv v13,v8,v9
vmsbc.vvm v14,v8,v9,v0
vmadc.vv v15,v8,v9
vse8.v v10,(s0)
addi a0,s0,8
vse8.v v12,(a0)
.macro mask reg, off
addi a0,s0,\off
vsm.v \reg,(a0)
.endm
mask v11,16
mask v13,17
mask v14,18
mask v15,19
csrw vxsat,zero
csrrwi zero,vxrm,1
vsmul.vv v16,v8,v8
addi a0,s0,24
vse8.v v16,(a0)
csrr t0,vxsat
sw t0,20(s0)
vwmul.vv v20,v8,v8
.macro mode rm, off
csrw vxsat,zero
csrrwi zero,vxrm,\rm
vnclip.wi v22,v20,7
vnclipu.wi v23,v20,6
addi a0,s0,\off
vse8.v v22,(a0)
addi a0,a0,8
vse8.v v23,(a0)
csrr t0,vxsat
sd t0,8(a0)
.endm
mode 0,32
mode 1,56
mode 2,80
mode 3,104
vwmul.vv v20,v9,v8
vnsra.wi v24,v20,2
vnsrl.wv v25,v20,v8
addi a0,s0,128
vse8.v v24,(a0)
addi a0,a0,8
vse8.v v25,(a0)
finish
