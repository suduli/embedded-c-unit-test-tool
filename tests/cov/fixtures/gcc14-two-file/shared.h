#ifndef SHARED_H
#define SHARED_H
int twice(int v);
static inline int clamp(int v) {
    if (v < 0)
        return 0;
    if (v > 100)
        return 100;
    return v;
}
#endif
