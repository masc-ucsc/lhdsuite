# Preserve inactive lanes and suppress their divide-by-zero exceptions.
.option norelax
.option norvc
auipc s0,0
addi s0,s0,1024
.ifndef USER
li t0,0x2600
csrs mstatus,t0
.endif
vsetivli zero,4,e32,m1,tu,mu
li t0,0x3f800000
vmv.v.x v2,t0
vmv.v.i v4,0
li t1,5
vmv.s.x v0,t1
vmerge.vvm v6,v4,v2,v0
vmv.v.i v8,-1
fence
vfdiv.vv v8,v2,v6,v0.t
vse32.v v8,(s0)
csrr t1,fflags
sd t1,16(s0)
vmfeq.vv v0,v2,v6
fence
vfsgnjn.vv v4,v6,v2,v0.t
addi t2,s0,24
vse32.v v4,(t2)
vfmin.vv v10,v4,v2
addi t2,s0,40
vse32.v v10,(t2)
finish
