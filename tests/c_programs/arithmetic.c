#include <stdio.h>

int add(int a, int b) {
    return a + b;
}

int multiply(int a, int b) {
    return a * b;
}

int main() {
    printf("%d\n", add(3, 4));
    printf("%d\n", multiply(6, 7));
    printf("%d\n", add(multiply(2, 3), multiply(4, 5)));
    return 0;
}
