# Six cold lines, with a byte overlay on the oldest. The fence waits
# for all retries. Check the merged value and each line after draining.
.option norelax
auipc s0, 0
addi s0, s0, 1024
li t0, 1
.irp off, 64, 128, 192, 256, 320, 384
  sd t0, \off(s0)
  addi t0, t0, 1
.endr
sb t0, 65(s0)
fence rw, rw
ld a0, 64(s0)
ld a1, 128(s0)
ld a2, 192(s0)
ld a3, 256(s0)
ld a4, 320(s0)
ld a5, 384(s0)
sd a0, 0(s0)
sd a1, 8(s0)
sd a2, 16(s0)
sd a3, 24(s0)
sd a4, 32(s0)
sd a5, 40(s0)
finish
