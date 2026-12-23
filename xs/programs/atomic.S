.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 41
sd t0, 0(s0)
lr.d.aq t1, (s0)
addi t1, t1, 1
sc.d.rl t2, t1, (s0)
sc.d t3, zero, (s0)
sd t2, 8(s0)
sd t3, 16(s0)
li t4, -1
amoadd.d t5, t4, (s0)
sd t5, 24(s0)
addi t6, s0, 4
amoswap.w zero, t4, (t6)
amomin.w a0, t0, (t6)
sd a0, 32(s0)
amominu.w a1, t0, (t6)
sd a1, 40(s0)
finish
