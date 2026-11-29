/* The polarity shapes again, but every call passes VOLATILE globals so GCC
   cannot constant-propagate the arguments into the body: whatever -O2 does
   to the condition records here is optimisation proper, not call-site
   specialisation. Each function is still called exactly once. */
volatile int va = 0;
volatile int vb = 1;
volatile int vc = 1;
volatile int vd = 0;
volatile int vflag = 1;
volatile int vzero = 0;
int g(int v) { return v; }
int n1(int a) { if (!a) return 1; return 0; }
int and_not(int a, int b) { if (a && !b) return 1; return 0; }
int not_and(int a, int b) { if (!(a && b)) return 1; return 0; }
int eq0(int a, int b) { if (a == 0 && b != 0) return 1; return 0; }
int tern_not(int a) { return !a ? 7 : g(9); }
int nested(int a, int b, int c) { if (a && !(b || !c)) return 1; return 0; }
int value_not_and(int a, int b) { return !(a && b); }
int value_and_not(int a, int b) { return a && !b; }
int main(void) {
    n1(va);
    and_not(vc, vd);
    not_and(vc, vc);
    eq0(va, vc);
    tern_not(va);
    nested(vc, vd, vc);
    value_not_and(vc, vc);
    value_and_not(vc, vd);
    return 0;
}
