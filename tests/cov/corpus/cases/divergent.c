static int divergent(int a, int b) { if ((a && b) || (a && !b)) { return 1; } return 0; }
int main(void) {
    divergent(1, 1); divergent(0, 1);
    return 0;
}
