# Signed and mixed-width arithmetic with register and scalar operands.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 2, e64, m1, tu, mu
li t0, 0x8001fffe00037fff
sd zero, 200(s0)
sd t0, 192(s0)
addi t1,s0,192
vle64.v v8,(t1)
li t0,0xfffdfffdfffdfffd
sd t0,16(t1)
sd zero,24(t1)
addi t1,t1,16
vle64.v v10,(t1)
vsetivli zero,4,e16,m1,tu,mu
li t2, -5
vwmul.vv v12,v8,v10
vwmulu.vv v14,v8,v10
vwmulsu.vv v16,v8,v10
vwmaccsu.vv v12,v10,v8
vwmaccus.vx v16,t2,v8
vwmaccsu.vx v14,t2,v8
vwaddu.vv v18,v8,v10
vwsub.wx v20,v18,t2
vwadd.wv v22,v20,v8
vse32.v v12,(s0)
.macro save reg, off
addi t1,s0,\off
vse32.v \reg,(t1)
.endm
save v14,16
save v16,32
save v18,48
save v20,64
save v22,80
vwredsum.vs v24,v8,v22
vwredsumu.vs v25,v8,v22
vsetivli zero,1,e32,m1,tu,mu
save v24,96
save v25,100
vsetivli zero,4,e32,m1,tu,mu
vsext.vf2 v24,v8
vzext.vf2 v25,v8
save v24,104
save v25,120
vmv2r.v v26,v24
save v26,136
save v27,152
finish
