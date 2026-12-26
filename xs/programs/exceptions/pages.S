.option norelax
.option norvc
# Map code at 1 GiB and use nonadjacent physical pages for the
# instruction at +4094 and the vector transfer at +0x4ff8.
auipc s1,0
addi t0,s1,512
csrw mtvec,t0
# Locked read/write/execute deny for 0x80007000, then allow the rest.
li t0,0x20001c00
csrw pmpaddr0,t0
li t0,-1
csrw pmpaddr1,t0
li t0,0x1f98
csrw pmpcfg0,t0
csrw pmpaddr0,zero
csrr t0,pmpaddr0
li t1,0x20001dff
bne t0,t1,fail
# Sv39 root, level 1 and level 0 at pages 8, 9 and 10.
li t0,0x8000
add t0,s1,t0
li t1,0x20002401
sd t1,8(t0)
li t2,0x1000
add t3,t0,t2
addi t1,t1,1024
sd t1,0(t3)
add t3,t3,t2
li t1,0x200000cf
sd t1,0(t3)
li t1,0x20000ccf
sd t1,8(t3)
li t1,0x200010c7
sd t1,32(t3)
li t1,0x200018c7
sd t1,40(t3)
li t1,0x20001cc7
sd t1,48(t3)
li t1,0x20001007
sd t1,56(t3)
ori t1,t1,0x40
sd t1,64(t3)
# addi a0,zero,42 followed by jalr zero,0(ra)
add t3,s1,t2
li t1,0x513
sh t1,-2(t3)
add t3,t3,t2
add t3,t3,t2
li t1,0x806702a0
sw t1,0(t3)
sh zero,4(t3)
fence.i
li t1,1
slli t1,t1,63
srli t0,t0,12
or t0,t0,t1
csrw satp,t0
sfence.vma
li t0,0x40000140
csrw mepc,t0
li t0,0x1800
csrc mstatus,t0
li t0,0xe00
csrs mstatus,t0
mret
.org 320
li t0,0x40000ffe
jalr ra,0(t0)
li t0,42
bne a0,t0,fail
li s0,0x40005000
addi s0,s0,-8
vsetivli a1,4,e32,m1,tu,mu
vmv.v.i v2,3
vse32.v v2,(s0)
vle32.v v4,(s0)
vse32.v v4,(s0)
ld t0,8(s0)
li t1,0x300000003
bne t0,t1,fail
li s2,0x40007000
li s3,0x40008000
# One scalar element crosses the page boundary as well.
li t1,0x511
sd t1,7(s0)
ld t2,7(s0)
bne t1,t2,fail
li s0,0x40006000
.org 416
ld t0,0(s0)
ld t0,0(s2)
sd t0,0(s3)
ebreak
fail:
.word 0xffffffff
j fail
.org 512
csrr t0,mcause
li t1,3
beq t0,t1,spin
csrr t0,mepc
addi t0,t0,4
csrw mepc,t0
mret
spin:
j spin
