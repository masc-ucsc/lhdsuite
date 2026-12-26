# Deliver a pending supervisor software interrupt to M mode. The
# interrupt can arrive anywhere in the wait loop. Check the vector,
# saved cause, MIE stack, pending-bit clear and return in the handler.
.option norelax
.option norvc
auipc s0,0
addi t0,s0,257
csrw mtvec,t0
li s1,0
csrsi mie,2
csrsi mip,2
csrsi mstatus,8
wait_irq:
beqz s1,wait_irq
csrr t0,mstatus
andi t0,t0,8
beqz t0,fail
csrr t0,mip
andi t0,t0,2
bnez t0,fail
.org 56
ebreak
fail:
.word 0xffffffff
j fail
.org 256
j stop
csrr t0,mcause
li t1,1
slli t1,t1,63
addi t1,t1,1
bne t0,t1,fail
csrr t0,mstatus
andi t0,t0,0x88
li t1,0x80
bne t0,t1,fail
csrci mip,2
li s1,1
mret
stop:
j stop
