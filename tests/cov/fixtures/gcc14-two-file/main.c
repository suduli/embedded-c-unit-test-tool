#include "shared.h"
static int never(int v) {
    return clamp(v);
}
int main(int argc, char **argv) {
    int low = clamp(-5);
    int doubled = twice(30);
    if (argc > 5)
        low = never(argv[0][0]);
    if (low + doubled == 60)
        return 0;
    return 1;
}
