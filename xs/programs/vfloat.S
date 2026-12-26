# Exercise renamed scalar sources and destinations, FMA, sticky flags,
# widening and narrowing, a reduction and an integer conversion.
.option norelax
.option norvc
auipc s0,0
addi s0,s0,1024
.ifndef USER
li t0,0x2600
csrs mstatus,t0
.endif
li t0,3
fcvt.s.w f3,t0
vsetivli zero,4,e32,m1,tu,mu
vmv.v.i v2,2
vfcvt.f.x.v v4,v2
vfadd.vv v6,v4,v4
vfmacc.vv v6,v4,v4
vse32.v v6,(s0)
vfsub.vf v8,v6,f3
vfmv.f.s f0,v8
fcvt.w.s t1,f0
sd t1,16(s0)
vfwadd.vv v10,v8,v4
vfncvt.f.f.w v12,v10
vfcvt.x.f.v v14,v12
addi t0,s0,24
vse32.v v14,(t0)
vfmv.s.f v16,f3
vfredosum.vs v18,v4,v16
vfmv.f.s f1,v18
fcvt.w.s t1,f1
sd t1,40(s0)
vfdiv.vv v20,v4,v4
vfsqrt.v v22,v20
addi t0,s0,48
vse32.v v22,(t0)
vmv.v.i v24,0
vfdiv.vv v26,v4,v24
csrr t1,fflags
sd t1,64(s0)
vfclass.v v28,v26
addi t0,s0,72
vse32.v v28,(t0)
finish
