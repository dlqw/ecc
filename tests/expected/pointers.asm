  .file "tests/c_programs/pointers.c"

  .text
  .globl swap
  .type swap, @function
swap:
  pushq %rbp
  movq %rsp, %rbp
  subq $96, %rsp
  movq %rdi, -8(%rbp)
  movq %rsi, -16(%rbp)
  movq -8(%rbp), %rax
  movslq (%rax), %rax
  movl %eax, -20(%rbp)
  movq -16(%rbp), %rax
  movslq (%rax), %rax
  pushq %rax
  movq -8(%rbp), %rax
  popq %rcx
  movl %ecx, (%rax)
  movq %rcx, %rax
  movslq -20(%rbp), %rax
  pushq %rax
  movq -16(%rbp), %rax
  popq %rcx
  movl %ecx, (%rax)
  movq %rcx, %rax
.L1:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size swap, .-swap

  .text
  .globl main
  .type main, @function
main:
  pushq %rbp
  movq %rsp, %rbp
  subq $96, %rsp
  movq $10, %rax
  movl %eax, -4(%rbp)
  movq $20, %rax
  movl %eax, -8(%rbp)
  leaq -4(%rbp), %rax
  pushq %rax
  leaq -8(%rbp), %rax
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call swap
  leaq .LC0(%rip), %rax
  pushq %rax
  movslq -4(%rbp), %rax
  pushq %rax
  movslq -8(%rbp), %rax
  pushq %rax
  popq %rdx
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call printf
  movq $0, %rax
  jmp .L2
.L2:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size main, .-main

  .section .rodata
.LC0:
  .string "%d %d\n"


  .section .note.GNU-stack,"",@progbits
