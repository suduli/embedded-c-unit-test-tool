# Second pass (lane B) — items needing a human

| item | what is needed | why it needs a human | where |
|---|---|---|---|
| B2 | Capture the four pending corpus cases (matrix, nested_full, coupled, divergent) at -O0, and every corpus case again at -O2, with the gcc:14 container (commands in tests/cov/corpus/README.md). Commit the .gcov.json files to tests/cov/fixtures/gcc14-corpus/, flip each expected/&lt;case&gt;.json to "captured" with its fixture path, and move the case names from PENDING into CAPTURED in tests/cov/test_mcdc_corpus.py. Compare through measure_mcdc: a disagreement with a hand-computed expectation is a finding to explain, never an edit to the expectation. | The Docker daemon was not running at any point of this run, and the queue forbids pulling images or installing a compiler. The -O2 comparison (condition direction, record placement) is likewise capture work. | tests/cov/corpus/, tests/cov/fixtures/gcc14-corpus/, tests/cov/test_mcdc_corpus.py |
