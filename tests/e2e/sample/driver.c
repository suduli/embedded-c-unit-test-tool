int classify(int a, int b);
int scale(int x);

int main(void)
{
#ifdef RUN_A
    classify(1, 1);
    classify(0, 10);
    scale(5);
#else
    classify(-1, 10);
    scale(-3);
    scale(200);
#endif
    return 0;
}
