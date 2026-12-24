# Mixed lengths, two link registers, and a branch that skips a nested call.
.option norelax
.option norvc
auipc s0, 0
addi s0, s0, 1024
li a0, 0
li a1, 16
1:
jal ra, outer
addi a1, a1, -1
bnez a1, 1b
sd a0, 0(s0)
finish
.option rvc
outer:
c.addi a0, 1
andi a2, a1, 1
c.beqz a2, 2f
jal t0, inner
2:
c.jr ra
inner:
c.addi a0, 4
c.jr t0
