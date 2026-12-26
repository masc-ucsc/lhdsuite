# A dependent FP divide and conversion, with serializing instructions
# to isolate the operation from overlapping vector execution.
.option norelax
.option norvc
auipc s0,0
addi s0,s0,1024
.ifndef USER
li t0,0x2600
csrs mstatus,t0
.endif
vsetivli zero,4,e32,m1,tu,mu
vmv.v.i v2,7
vfcvt.f.x.v v4,v2
fence
vfdiv.vv v6,v4,v4
fence
vse32.v v6,(s0)
csrr t1,fflags
sd t1,16(s0)
finish
