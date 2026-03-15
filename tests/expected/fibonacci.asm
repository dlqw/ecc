  .file "tests/c_programs/fibonacci.c"

  .text
  .globl fib
  .type fib, @function
fib:
  pushq %rbp
  movq %rsp, %rbp
  subq $80, %rsp
  movl %edi, -4(%rbp)
  movq $1, %rax
  pushq %rax
  movslq -4(%rbp), %rax
  popq %rcx
  cmpq %rcx, %rax
  setle %al
  movzbq %al, %rax
  cmpq $0, %rax
  je .L3
  movslq -4(%rbp), %rax
  jmp .L1
.L3:
  movq $2, %rax
  pushq %rax
  movslq -4(%rbp), %rax
  popq %rcx
  subq %rcx, %rax
  pushq %rax
  popq %rdi
  xorl %eax, %eax
  call fib
  pushq %rax
  movq $1, %rax
  pushq %rax
  movslq -4(%rbp), %rax
  popq %rcx
  subq %rcx, %rax
  pushq %rax
  popq %rdi
  xorl %eax, %eax
  call fib
  popq %rcx
  addq %rcx, %rax
  jmp .L1
.L1:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size fib, .-fib

  .text
  .globl main
  .type main, @function
main:
  pushq %rbp
  movq %rsp, %rbp
  subq $80, %rsp
  movq $0, %rax
  pushq %rax
  leaq -4(%rbp), %rax
  popq %rcx
  movl %ecx, (%rax)
  movq %rcx, %rax
.L5:
  movq $10, %rax
  pushq %rax
  movslq -4(%rbp), %rax
  popq %rcx
  cmpq %rcx, %rax
  setl %al
  movzbq %al, %rax
  cmpq $0, %rax
  je .L6
  leaq .LC0(%rip), %rax
  pushq %rax
  movslq -4(%rbp), %rax
  pushq %rax
  popq %rdi
  xorl %eax, %eax
  call fib
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call printf
.L7:
  leaq -4(%rbp), %rax
  movq (%rax), %rcx
  movq %rcx, %rdx
  incq %rdx
  movq %rdx, (%rax)
  movq %rcx, %rax
  jmp .L5
.L6:
  movq $0, %rax
  jmp .L4
.L4:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size main, .-main

  .section .rodata
.LC0:
  .string "%d\n"


  .section .note.GNU-stack,"",@progbits
