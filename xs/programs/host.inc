# The hardware test stops at a breakpoint. In user mode write the same
# signature to stdout and exit, without executing privileged instructions.
.macro finish
.ifdef USER
  mv a1, s0
  li a0, 1
  li a2, BYTES
  li a7, 64
  ecall
  li a0, 0
  li a7, 93
  ecall
.else
  ebreak
.endif
.endm
