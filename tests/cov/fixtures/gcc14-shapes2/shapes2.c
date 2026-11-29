#define WRAP(x) (!(x))
#define BOTH(x, y) ((x) && (y))
typedef struct { int tag; } rec_t;
static int nested_ternary(int a, int b, int c) { return a ? (b ? c : 0) : 0; }
static int negated_ternary(int a, int b) { return !a ? b : 0; }
static int macro_negated(int a) { if (WRAP(a)) { return 1; } return 0; }
static int macro_negated_both(int a, int b) { if (!BOTH(a, b)) { return 1; } return 0; }
static int compare_chain(int x, int y) { if (x == 0 || y != 1) { return 1; } return 0; }
static int negated_compare(int x) { if (!(x != 0)) { return 1; } return 0; }
static int double_negate_loop(int n, int a) { int seen = 0; for (int i = 0; i < n && !!a; ++i) { seen = 1; } return seen; }
static int switch_in_condition(int a, int b) { switch (a) { case 1: if (b != 0) { return 1; } break; default: break; } return 0; }
static int bool_condition(_Bool flag, int b) { if (flag && b == 2) { return 1; } return 0; }
static int pointer_condition(const rec_t *p, int b) { if (p && p->tag == 7 && b) { return 1; } return 0; }
static int ternary_condition(int a, int b, int c) { if ((a ? b : c) && a) { return 1; } return 0; }
int main(void) {
    rec_t r = { 7 };
    nested_ternary(1, 1, 5);
    negated_ternary(0, 3);
    macro_negated(0);
    macro_negated_both(1, 0);
    compare_chain(0, 1);
    negated_compare(0);
    double_negate_loop(2, 1);
    switch_in_condition(1, 1);
    bool_condition(1, 2);
    pointer_condition(&r, 1);
    ternary_condition(1, 1, 0);
    return 0;
}
