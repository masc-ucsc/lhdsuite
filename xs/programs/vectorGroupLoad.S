# Load and consume an entire LMUL8 group. The first 32 elements
# cover eight physical registers at VLEN=128 and four at VLEN=256.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
li t1, 32
vsetvli zero, t1, e32, m8, tu, mu
addi a0, s0, 192
vid.v v8
vadd.vi v8, v8, 1
vse32.v v8, (a0)
fence rw,rw
vle32.v v16, (a0)
vadd.vv v24, v16, v16
vse32.v v24, (s0)
finish
