    .section .data
.LC0:
    .string "Hello, World!\n"
    .section .text
    .globl main
main:
    pushq %rbp
    movq %rsp, %rbp
    subq $0, %rsp
    leaq .LC0(%rip), %rdi
    xorb %al, %al
    callq printf
    movl $0, %eax
    jmp .Lmain_ret
.Lmain_ret:
    movq %rbp, %rsp
    popq %rbp
    ret
