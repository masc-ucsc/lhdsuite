# Scatter eight halfwords through byte offsets, then gather in reverse.
.option norelax
auipc s0, 0
addi s0, s0, 1024
.ifndef USER
li t0, 0x600
csrs mstatus, t0
.endif
vsetivli zero, 8, e8, m1, tu, mu
vid.v v1
vsll.vi v2, v1, 1
vrsub.vi v3, v2, 14
vsetivli zero, 8, e16, m1, tu, mu
vid.v v4
vadd.vi v4, v4, 10
vsuxei8.v v4, (s0), v2
vloxei8.v v6, (s0), v3
addi a1, s0, 16
vse16.v v6, (a1)
# Round-trip one mask byte and use it to control a second gather.
vand.vi v8, v4, 1
vmseq.vi v0, v8, 1
addi a1, s0, 32
sd zero, (a1)
vsm.v v0, (a1)
vmclr.m v0
vlm.v v0, (a1)
vluxei8.v v6, (s0), v2, v0.t
addi a1, a1, 8
vse16.v v6, (a1)
finish
