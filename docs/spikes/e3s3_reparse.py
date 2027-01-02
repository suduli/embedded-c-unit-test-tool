"""Issue #500: fresh parse against libclang reparse, on one large file."""
import statistics, subprocess, sys, tempfile, time
from pathlib import Path
from clang.cindex import Index, TranslationUnit

headers = "".join(f"#include <{h}>\n" for h in ("stdio.h", "stdlib.h", "string.h", "stdint.h", "math.h"))
body = "".join(f"int f{i}(int a, int b) {{ int r = 0; if (a > 0 && b > 0) {{ r = a + b; }} else {{ r = a - b; }} return r; }}\n" for i in range(5000))
out = subprocess.run(["gcc", "-xc", "-E", "-v", "-"], input="", capture_output=True, text=True).stderr
dirs = [l.strip() for l in out.split("#include <...> search starts here:")[1].split("End of search list.")[0].splitlines() if l.strip()]
args = ["-std=c11", "--target=x86_64-w64-mingw32"] + [a for d in dirs for a in ("-isystem", d)]

def timed(call):
    start = time.perf_counter(); result = call(); return time.perf_counter() - start, result

for name, head in (("no includes", ""), ("with system headers", headers)):
    with tempfile.TemporaryDirectory() as work:
        path = Path(work) / "big.c"; path.write_text(head + body)
        for label, options in (("plain", 0), ("preamble", TranslationUnit.PARSE_PRECOMPILED_PREAMBLE)):
            index = Index.create()
            fresh = [timed(lambda: index.parse(str(path), args=args, options=options))[0] for _ in range(5)]
            unit = index.parse(str(path), args=args, options=options)
            unit.reparse()  # builds the preamble
            again = []
            for n in range(5):
                path.write_text(head + body + f"int extra{n};\n")
                again.append(timed(unit.reparse)[0])
            errors = sum(d.severity >= 3 for d in unit.diagnostics)
            print(f"{name:20} {label:9} fresh {statistics.median(fresh):.3f}s reparse {statistics.median(again):.3f}s errors {errors}")
