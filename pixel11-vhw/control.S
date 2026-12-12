.section .text
.global _start
_start:
    b       boot
    .long   0
    .quad   0x80000
    .quad   _end - _start
    .quad   0x8
    .quad   0, 0, 0
    .long   0x644d5241
    .long   0

boot:
    mov     w1, #0x0dd0
    movk    w1, #0xedfe, lsl #16
    ldr     w2, [x0]
    cmp     w1, w2
    adr     x3, invalid_fdt
    b.ne    uart_init
    adr     x3, pass
uart_init:
    mov     x9, #0x09000000
    mov     w1, #0x60
    str     w1, [x9, #0x2c]
    mov     w1, #0x301
    str     w1, [x9, #0x30]
send:
    ldrb    w0, [x3], #1
    cbz     w0, done
ready:
    ldr     w1, [x9, #0x18]
    tbnz    w1, #5, ready
    str     w0, [x9]
    b       send
done:
    dsb     sy
    mov     w0, #8
    movk    w0, #0x8400, lsl #16
    hvc     #0
wait:
    wfi
    b       wait

pass:
    .asciz "CUBS-LAB-CONTROL: AArch64 entry, DTB and PL011 OK\r\n"
invalid_fdt:
    .asciz "CUBS-LAB-CONTROL: invalid DTB\r\n"
    .balign 8
_end:
