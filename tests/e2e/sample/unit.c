int limit = 10;

int clamp_step(int value);

int classify(int a, int b)
{
    if ((a > 0 && b > 0) || a == limit) {
        return 1;
    }
    return 0;
}

int scale(int x)
{
    int s = clamp_step(x);
    if (s > limit && x != 0) {
        return s - limit;
    }
    return s;
}
