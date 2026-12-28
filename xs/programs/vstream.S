# Both 128-bit halves of a wide destination, masked holes, an empty
# sector, a short tail and a dependent ALU followed by a masked store.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0,0x600
csrs mstatus,t0
.endif
addi a0,s0,192
li t0,0x807060504030201
.set j,0
.rept 8
sd t0,(8*j)(a0)
addi t0,t0,1
sd zero,(8*j+64)(s0)
.set j,j+1
.endr
li t0,0x15550000f001ffff
sd t0,64(a0)
addi t1,a0,64
sd zero,8(t1)
vsetivli zero,2,e64,m1,tu,mu
vle64.v v0,(t1)
li t2,64
vsetvli zero,t2,e8,m4,tu,mu
li t0,0xfefefefefefefefe
.set j,0
.rept 8
sd t0,(16+8*j)(t1)
.set j,j+1
.endr
addi t1,t1,16
vle8.v v8,(t1)
li t2,61
vsetvli zero,t2,e8,m4,tu,mu
vle8.v v8,(a0),v0.t
vadd.vi v12,v8,1
addi a1,s0,64
vse8.v v12,(a1),v0.t
li t2,64
vsetvli zero,t2,e8,m4,tu,mu
vse8.v v8,(s0)
finish
