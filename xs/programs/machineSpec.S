# An Sv39 superpage maps 64 GiB to RAM. Keep fetch in machine mode
# while MPRV applies supervisor translation to the data side.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, -1
csrw pmpaddr0, t0
li t0, 31
csrw pmpcfg0, t0
li t0, 0x8000000000080000
csrw satp, t0
sfence.vma
li t0, 0x1800
csrc mstatus, t0
li a0, 0x1000000300
li t0, 0x20800
csrs mstatus, t0
ld t1, 0(a0)
ld t2, 8(a0)
add t3, t1, t2
sd t3, 256(a0)
ld t4, 256(a0)
addi t4, t4, 1
sd t4, 264(a0)
finish
.org 512
.quad 0x200000c7
.org 768
.quad 37, 5
