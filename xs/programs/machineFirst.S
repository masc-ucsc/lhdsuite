# Inject a fault in byte eight of a packed fault-only-first request.
# Preserve the two earlier elements, shorten VL and clear vstart.
.option norelax
auipc s0,0
addi s0,s0,1024
li t0,0x600
csrs mstatus,t0
li t0,0x1122334455667788
sd t0,0(s0)
sd zero,8(s0)
vsetivli zero,4,e32,m1,tu,mu
vmv.v.i v8,-1
vle32ff.v v8,(s0)
csrr t0,vl
csrr t1,vstart
sd t0,16(s0)
sd t1,24(s0)
vse32.v v8,(s0)
finish
