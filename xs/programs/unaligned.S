# An unaligned store and load cross a cache line. Check both the
# reconstructed value and the untouched bytes on either side.
.option norvc
.option norelax
auipc s0,0
addi s0,s0,1024
li t0,-1
sd t0,56(s0)
sd t0,64(s0)
li t1,0x123456789abcdef
sd t1,61(s0)
ld t2,61(s0)
sd t2,0(s0)
ld t3,56(s0)
sd t3,8(s0)
ld t4,64(s0)
sd t4,16(s0)
lh t5,63(s0)
sd t5,24(s0)
finish
