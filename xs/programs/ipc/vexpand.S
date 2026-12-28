# A full-register, nonzero widening add followed by a narrowing shift.
.option norelax
.option norvc
auipc s0,0
addi s0,s0,1024
li t0,0x600
.ifdef USER
nop
.else
csrs mstatus,t0
.endif
addi a0,s0,192
li t0,0x800000007fffffff
li t1,0x100000002
sd t0,0(a0)
sd t1,8(a0)
fence rw,rw
vsetivli zero,4,e32,m1,tu,mu
vle32.v v8,(a0)
vwadd.vv v12,v8,v8
vnsra.wi v16,v12,1
vse32.v v16,(s0)
finish
