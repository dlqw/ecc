  .file "tests/c_programs/hello.c"

  .text
  .globl main
  .type main, @function
main:
  pushq %rbp
  movq %rsp, %rbp
  subq $64, %rsp
  leaq .LC0(%rip), %rax
  pushq %rax
  popq %rdi
  xorl %eax, %eax
  call printf
  movq $0, %rax
  jmp .L1
.L1:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size main, .-main

  .section .rodata
.LC0:
  .string "Hello, World!\n"


  .section .note.GNU-stack,"",@progbits
