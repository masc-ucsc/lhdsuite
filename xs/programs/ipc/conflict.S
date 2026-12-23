# Five zero-filled lines map to one four-way L1D set after VPN folding.
# Each load determines the next address. On later laps, capacity at L1
# and hits at L2 determine the dependent load latency.
.option norvc
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 8
li a0, 0
li t1, 0
1:
.irp page, 5,10,15,17,20
lui a1, \page
add t1, s0, t1
add t1, t1, a1
ld t1, 0(t1)
add a0, a0, t1
addi a0, a0, 1
.endr
addi t0, t0, -1
bnez t0, 1b
sd a0, 0(s0)
finish
