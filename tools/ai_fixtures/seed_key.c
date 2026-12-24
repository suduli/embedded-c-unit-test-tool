/* baseline: 0 1 */
int seed_key(int seed, int level)
{
    if (seed == 0) {
        return 0;
    }
    if (level == 1) {
        return seed ^ 0x5a5a;
    }
    if (level == 3) {
        return ~seed;
    }
    return -1;
}
