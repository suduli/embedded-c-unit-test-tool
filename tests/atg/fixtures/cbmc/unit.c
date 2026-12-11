#include <stdbool.h>

enum mode { OFF = 0, ON = 5 };

struct window { int low; unsigned char flags[2]; };

int sensor_read(int channel);
void log_value(int v);

struct window cfg;
int table[2];
static unsigned total;

int classify(int a, bool armed, enum mode m, char key)
{
    int s = sensor_read(1) + sensor_read(2);
    if (s > cfg.low && a > 0) {
        log_value(s);
        return 1;
    }
    if (armed && m == ON && key == 'z' && cfg.flags[1] == 9 && table[1] == 6) {
        total++;
        return 2;
    }
    return 0;
}

int spin(int n)
{
    int i;
    int seen = 0;
    for (i = 0; i < n; i++) {
        seen++;
    }
    if (seen == 50) {
        return 1;
    }
    return 0;
}

float scale(float x)
{
    if (x > 1.25f) {
        return x;
    }
    return 0.0f;
}
