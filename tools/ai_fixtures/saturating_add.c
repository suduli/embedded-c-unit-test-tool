/* baseline: 1 1 */
int saturating_add(int a, int b)
{
    if (b > 0 && a > 32767 - b) {
        return 32767;
    }
    if (b < 0 && a < -32768 - b) {
        return -32768;
    }
    return a + b;
}
