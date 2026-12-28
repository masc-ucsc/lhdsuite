# Adjacent LMUL2 loads from different lines feed both sources of one add.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
li t0, 0x600
.ifdef USER
nop
.else
csrs mstatus, t0
.endif
addi a0, s0, 192
.set j, 0
.rept 16
li t1, (j+1)
sd t1, (8*j)(a0)
.set j, j+1
.endr
addi a1, a0, 64
fence rw,rw
vsetivli zero, 4, e64, m2, tu, mu
vle64.v v8, (a0)
vle64.v v12, (a1)
vadd.vv v16, v8, v12
vse64.v v16, (s0)
finish
