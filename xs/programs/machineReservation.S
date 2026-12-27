# A short wait with no reservation falls through. WRS.NTO waits for
# expiry, then the SC must fail. Check that a fresh pair still works.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 42
sd t0, 0(s0)
.word 0x01d00073
lr.d t1, (s0)
.word 0x00d00073
sc.d t2, zero, (s0)
lr.d t3, (s0)
addi t3, t3, 1
sc.d t4, t3, (s0)
sd t2, 8(s0)
sd t4, 16(s0)
finish
