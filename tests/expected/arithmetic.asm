  .file "tests/c_programs/arithmetic.c"

  .text
  .globl add
  .type add, @function
add:
  pushq %rbp
  movq %rsp, %rbp
  subq $80, %rsp
  movl %edi, -4(%rbp)
  movl %esi, -8(%rbp)
  movslq -8(%rbp), %rax
  pushq %rax
  movslq -4(%rbp), %rax
  popq %rcx
  addq %rcx, %rax
  jmp .L1
.L1:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size add, .-add

  .text
  .globl multiply
  .type multiply, @function
multiply:
  pushq %rbp
  movq %rsp, %rbp
  subq $80, %rsp
  movl %edi, -4(%rbp)
  movl %esi, -8(%rbp)
  movslq -8(%rbp), %rax
  pushq %rax
  movslq -4(%rbp), %rax
  popq %rcx
  imulq %rcx, %rax
  jmp .L2
.L2:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size multiply, .-multiply

  .text
  .globl main
  .type main, @function
main:
  pushq %rbp
  movq %rsp, %rbp
  subq $64, %rsp
  leaq .LC0(%rip), %rax
  pushq %rax
  movq $3, %rax
  pushq %rax
  movq $4, %rax
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call add
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call printf
  leaq .LC1(%rip), %rax
  pushq %rax
  movq $6, %rax
  pushq %rax
  movq $7, %rax
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call multiply
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call printf
  leaq .LC2(%rip), %rax
  pushq %rax
  movq $2, %rax
  pushq %rax
  movq $3, %rax
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call multiply
  pushq %rax
  movq $4, %rax
  pushq %rax
  movq $5, %rax
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call multiply
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call add
  pushq %rax
  popq %rsi
  popq %rdi
  xorl %eax, %eax
  call printf
  movq $0, %rax
  jmp .L3
.L3:
  movq %rbp, %rsp
  popq %rbp
  ret
  .size main, .-main

  .section .rodata
.LC0:
  .string "%d\n"
.LC1:
  .string "%d\n"
.LC2:
  .string "%d\n"


  .section .note.GNU-stack,"",@progbits
