static int nested(int a, int b, int c) { if (a && (b || c)) { return 1; } return 0; }
int main(void) {
    nested(1, 0, 1); nested(1, 1, 0); nested(1, 0, 0); nested(0, 0, 0);
    return 0;
}
