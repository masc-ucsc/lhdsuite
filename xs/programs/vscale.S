# Signed and logical fixed-point shifts using all four rounding modes.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 0x600
.ifdef USER
  nop
.else
  csrs mstatus, t0
.endif
vsetivli zero, 8, e8, m1, tu, mu
li t0, 0xfffdfb0907050301
sd t0, 0(s0)
vle8.v v1, (s0)
vmv.v.i v2, 1
csrwi vxrm, 0
vssra.vi v3, v1, 1
addi t0, s0, 8
vse8.v v3, (t0)
csrwi vxrm, 1
vssrl.vv v4, v1, v2
addi t0, s0, 16
vse8.v v4, (t0)
csrwi vxrm, 2
li t1, 2
vssra.vx v5, v1, t1
addi t0, s0, 24
vse8.v v5, (t0)
csrwi vxrm, 3
vssrl.vi v6, v1, 2
addi t0, s0, 32
vse8.v v6, (t0)
vsetivli zero, 1, e64, m1, tu, mu
vssrl.vi v7, v1, 31
addi t0, s0, 40
vse64.v v7, (t0)
finish
