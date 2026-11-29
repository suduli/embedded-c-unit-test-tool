static int coupled(int a, int b, int c) { if ((a && b) || (b && c)) { return 1; } return 0; }
int main(void) {
    coupled(1, 1, 0); coupled(0, 1, 1); coupled(1, 0, 1);
    return 0;
}
