# WP-GUI-10 Tabular Test Case Editor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** implemented on `feature/133-test-case-editor` (2026-12-23), started on the drafted criteria and defaults. Work item: [#133](https://github.com/suduli/embedded-c-unit-test-tool/issues/133). Evidence: `docs/verification/WP-GUI-10-analysis.md`.

**Goal:** Let a user add, edit, copy and delete data-driven test cases in the window, in a table with one row per case.

**Architecture:** Three new engine commands do all the work: `test-case-form` (which columns a function has), `test-case-show` (what a `.tests` file holds) and `test-case-save` (apply edits). The window has a Qt-free edit session that turns table edits into one `test-case-save` call, and a thin Qt tab on top. The `.tests` file stays the only stored form.

**Tech Stack:** Python 3.11+, PySide6 (existing optional `gui` extra), pytest. No new dependency.

**Spec:** `SRS-001-requirements.md` TOOL-UIX-150 (owned here); TOOL-UIX-010 and TOOL-TCD-020/030/040/140 (must keep holding); `design/trace/design-elements.yaml` DSN-GUI-080; `PLAN-001` §5.5 WP-GUI-10.

## Proposed acceptance criteria

PLAN-001 records none for this package. The owner accepts or changes these before work starts.

1. For a chosen unit and function, the table shows one row per case and one column per input parameter, accessed global (initial value), return value and accessed global (expected value).
2. Add, edit, copy and delete are saved to the `.tests` file, and `generate-harness --test-cases` accepts the result.
3. A case's id never changes after it is created, and no two cases of a unit share an id.
4. Saving changes only what was edited. Stubs, requirements, suites, tolerances, nested values, origin and unknown fields of every case survive.
5. A file changed by someone else since it was loaded is not overwritten; the user is told.
6. Comments are never dropped without the user agreeing.
7. Unsaved edits are not lost by switching unit, reloading the tree or closing the window without a question.
8. Everything the tab does can be done with the three `ectt` commands.

## Global Constraints

- The window calls the engine only through `ectt.gui.engine.call` (TOOL-UIX-010).
- Case values are strings, stored as typed. Type checks, enum names and nested trees belong to WP-GUI-11 (#134); stub editing to WP-GUI-12 (#135); ranges to WP-GUI-13 (#136).
- All user-visible text goes through `ectt.core.text.message`; new keys go in `src/ectt/core/text.py`.
- JSON output uses `ectt.core.determinism.canonical_json`. No timestamps (TOOL-NFR-060).
- Every new command and option is documented in `docs/user/commands.md` (enforced by `tests/core/test_user_docs.py`).
- Each new test names its requirement in the docstring: `verifies: TOOL-UIX-150`.
- Branch `feat/133-test-case-editor` from `origin/main`, in its own worktree. Other sessions use the main checkout.
- Post progress on #133 after each task.

**Test environment.** `Unit/.venv` has no PySide6, ruff or mypy. `E:/projects/UDS_Simulator/ectt-board-venv` has all of them. From the worktree root, in Git Bash:

```bash
export PYTHONPATH="$(pwd -W)/src;$(pwd -W)/tools" QT_QPA_PLATFORM=offscreen
PY=E:/projects/UDS_Simulator/ectt-board-venv/Scripts/python.exe
$PY -c "import ectt; print(ectt.__file__)"   # must print a path in this worktree
```

## Review Focus

1. The file has a comment: the user is asked before it is dropped (Tasks 2 and 5).
2. The file was edited in a text editor while the tab was open: the save is refused and the edits stay in the table (Tasks 2 and 4).
3. A blank cell: it means "not given", not an empty string, and a missing parameter is pointed out before a run fails on it (Task 4).
4. A case already holding a nested path (`g_frame.header.len`) or a composite return: shown, and kept on save (Tasks 2 and 3).
5. A unit with no `.tests` file yet: the first save creates `tests/<unit key>.tests` (Tasks 2 and 4).

## File Structure

| File | Responsibility |
|---|---|
| Create `src/ectt/tcm/edit.py` | Apply edits to a `TestCasesFile`; no file access |
| Create `src/ectt/cli/test_case_commands.py` | The three commands |
| Create `src/ectt/gui/caseeditor.py` | Edit session without Qt |
| Create `src/ectt/gui/caseeditorpanel.py` | The "Test cases" tab |
| Modify `src/ectt/api/catalogue.py`, `src/ectt/cli/dispatch.py`, `src/ectt/core/text.py` | Register commands and text |
| Modify `src/ectt/gui/treepanel.py`, `src/ectt/gui/window.py` | Open the editor from the tree; add the tab |
| Modify `docs/user/commands.md`, `docs/user/gui.md` | User documentation |
| Create `tests/tcm/test_edit.py`, `tests/cli/test_test_case_commands.py`, `tests/gui/test_case_editor_model.py`, `tests/gui/test_case_editor_panel.py` | Tests |

---

### Task 1: Apply edits to a test case file model

**Files:** Create `src/ectt/tcm/edit.py`; Test `tests/tcm/test_edit.py`

**Interfaces:**
- Consumes: `DataDrivenTestCase`, `TestCasesFile`, `refresh_digest` from `ectt.tcm.datacases`; `InvalidTestCaseError`, `DuplicateTestCaseError` from `ectt.tcm.errors`.
- Produces:

```python
@dataclass(frozen=True)
class CaseEdit:
    case_id: str
    unit: str
    function: str
    # Key present with text: set. Key present with None: remove. Key absent: leave as it is.
    parameters: Mapping[str, str | None] = field(default_factory=dict)
    global_inits: Mapping[str, str | None] = field(default_factory=dict)
    global_finals: Mapping[str, str | None] = field(default_factory=dict)
    return_value: str | None = None
    set_return: bool = False      # False: leave the return expectation as it is
    copy_of: str = ""             # new case only: start from this case of the same file

def apply_edits(doc: TestCasesFile, edits: Sequence[CaseEdit], remove: Collection[str] = ()) -> TestCasesFile
def next_case_id(function: str, taken: Collection[str]) -> str
```

Rules the signatures do not show:
- An edit whose id is in the file updates it; `unit` and `function` must match it, or `InvalidTestCaseError`. An id not in the file creates a case with origin `human`.
- Only edited cases go through `refresh_digest`. An untouched case keeps its recorded digest, so one that was stale stays stale.
- An edit that changes nothing leaves the case object equal to the original, digest included.
- `copy_of` copies values, stubs, tolerances, requirements and suites, with origin `human`. An unknown source is `InvalidTestCaseError`.
- Removing an id that is not there, or editing and removing the same id, is `InvalidTestCaseError`. Two edits with one id is `DuplicateTestCaseError`.
- `next_case_id` returns `<function>.<n>`, where n is one more than the highest number already used for that function, starting at 1.

- [ ] **Step 1: Write the failing tests** in `tests/tcm/test_edit.py`

```python
"""verifies: TOOL-UIX-150, TOOL-TCD-140"""
RICH = refresh_digest(DataDrivenTestCase(
    case_id="add.1", unit="src/calc.c", function="add",
    inputs=TestCaseInputs({"a": "1", "b": "2"}, {"g_frame.header.len": "4"}),
    expected=TestCaseExpected({"code": "0"}, {"g_sum": "3"}, {}, {"g_sum": {"absolute": "0.1"}}),
    stubs=(StubSpec("read", "return", ("7",)),),
    requirements=("REQ-1",), suites=("smoke",), extra={"note": "keep"},
))
DOC = TestCasesFile(1, (RICH,), extra={"owner": "me"})

def edit(**kw): return CaseEdit(**{"case_id": "add.1", "unit": "src/calc.c", "function": "add", **kw})

def test_an_edit_changes_only_the_named_value():
    out = apply_edits(DOC, [edit(parameters={"a": "9"})])
    case = out.cases[0]
    assert case.inputs.parameters == {"a": "9", "b": "2"}
    assert not case.stale and case.content_digest != RICH.content_digest
    assert replace(case, inputs=RICH.inputs, recorded_digest=None, content_digest="") == replace(
        RICH, recorded_digest=None, content_digest="")
    assert out.extra == {"owner": "me"}

def test_none_removes_and_an_absent_key_is_left():
    case = apply_edits(DOC, [edit(global_finals={"g_sum": None})]).cases[0]
    assert case.expected.global_finals == {} and case.inputs == RICH.inputs
    assert case.expected.comparison == {}          # a tolerance with no expectation is refused later

def test_an_edit_that_changes_nothing_keeps_the_case():
    assert apply_edits(DOC, [edit(parameters={"a": "1"})]) == DOC

def test_an_untouched_stale_case_stays_stale():
    stale = replace(RICH, case_id="add.2", recorded_digest="0" * 64)
    out = apply_edits(replace(DOC, cases=(RICH, stale)), [edit(parameters={"a": "9"})])
    assert out.cases[1] == stale and out.cases[1].stale

def test_a_new_case_and_a_copy():
    out = apply_edits(DOC, [
        edit(case_id="add.2", parameters={"a": "5", "b": "6"}, return_value="11", set_return=True),
        edit(case_id="add.3", copy_of="add.1", parameters={"a": "0"}),
    ])
    new, copy = out.cases[1:]
    assert new.expected.return_value == "11" and new.origin.author == "human" and not new.stale
    assert copy.stubs == RICH.stubs and copy.inputs.parameters == {"a": "0", "b": "2"}

@pytest.mark.parametrize("edits, remove, error", [
    ([edit(function="sub")], (), InvalidTestCaseError),
    ([edit(case_id="x", copy_of="gone")], (), InvalidTestCaseError),
    ([edit()], ("add.1",), InvalidTestCaseError),
    ([], ("gone",), InvalidTestCaseError),
    ([edit(), edit()], (), DuplicateTestCaseError),
])
def test_refusals(edits, remove, error):
    with pytest.raises(error):
        apply_edits(DOC, edits, remove)

def test_next_case_id_does_not_fill_gaps():
    assert next_case_id("add", []) == "add.1"
    assert next_case_id("add", ["add.1", "add.7", "add.x", "sub.9"]) == "add.8"
```

- [ ] **Step 2: Run and see it fail:** `$PY -m pytest tests/tcm/test_edit.py -q` → `ModuleNotFoundError: ectt.tcm.edit`
- [ ] **Step 3: Implement `apply_edits` and `next_case_id`.** When a `global_finals` or return expectation is removed, remove its `comparison` entry too.
- [ ] **Step 4: Run again:** all pass.
- [ ] **Step 5: Commit:** `Test case edits that change only what was edited (#133)`

---

### Task 2: `test-case-show` and `test-case-save`

**Files:** Create `src/ectt/cli/test_case_commands.py`; Modify `src/ectt/cli/dispatch.py`, `src/ectt/api/catalogue.py`, `src/ectt/core/text.py`, `docs/user/commands.md`; Test `tests/cli/test_test_case_commands.py`

**Interfaces:**
- Consumes: Task 1; `load_test_cases_file`, `save_test_cases_file`; `Project.open(root)`; `validate_project_path`. Follow `scope_commands.py` for layout, `HANDLERS` and argument text.
- Produces two commands.

`ectt test-case-show --root R --file tests/calc.tests`

```json
{"cases": [{"id": "add.1", "unit": "src/calc.c", "function": "add", "stale": false,
            "author": "human", "parameters": {"a": "1"}, "globals": {}, "return": "3",
            "expected_globals": {}, "expected_out_parameters": {}, "stubs": ["read"]}],
 "comments": 0, "digest": "<sha256 of the file bytes>", "file": "tests/calc.tests"}
```

A missing file is not an error: `cases` is `[]` and `digest` is `""`. A composite return is given as its mapping.

`ectt test-case-save --root R --file F --edits JSON --digest D [--remove JSON] [--discard-comments]`

- `--edits` is a JSON list of `{"id", "unit", "function", "parameters", "globals", "return", "expected_globals", "copy_of"}`. The first three are required. `null` removes a value; an absent key leaves it. An unknown key is refused.
- `--digest` is the value `test-case-show` gave (`""` for a new file).
- Prints the same JSON as `test-case-show`, for the file as saved.

Refusals are `CliError` with these reasons: `invalid_json_list` (reuse), `invalid_edit`, `test_cases_changed` (digest differs), `not_a_test_case_file` (not under `tests/`, not ending `.tests`, or resolving outside the project through a link), `duplicate_case_id` (a new id already used for that unit in another `.tests` file). `CommentPreservationError` passes through unchanged.

- [ ] **Step 1: Write the failing tests.** Use the `_ectt` helper from `tests/cli/test_scope_commands.py` and `_case` / `_project` from `tests/rep/test_tree.py`.

```python
FILE = "tests/calc.tests"
def show(root): return json.loads(_ectt("test-case-show", "--root", str(root), "--file", FILE)[1])
def save(root, edits, digest, *more, file=FILE):
    return _ectt("test-case-save", "--root", str(root), "--file", file, "--edits", json.dumps(edits), "--digest", digest, *more)
def one(**kw): return {"id": "c.1", "unit": UNIT, "function": "add", **kw}

def test_show_then_save_then_show(tmp_path):
    """verifies: TOOL-UIX-150, TOOL-UIX-010"""
    _project(tmp_path, [_case("c.1", "add")])
    before = show(tmp_path)
    assert before["cases"][0]["parameters"] == {"a": "1"} and before["comments"] == 0
    code, out, err = save(tmp_path, [one(parameters={"a": "-5"})], before["digest"])
    assert code == EXIT_SUCCESS, err
    assert json.loads(out) == show(tmp_path) and show(tmp_path)["cases"][0]["parameters"] == {"a": "-5"}

def test_a_file_changed_since_it_was_shown_is_not_overwritten(tmp_path):
    _project(tmp_path, [_case("c.1", "add")]); digest = show(tmp_path)["digest"]
    save_test_cases_file(TestCasesFile(1, (_case("c.1", "add", a="8"),)), tmp_path / FILE)
    kept = (tmp_path / FILE).read_bytes()
    code, _, err = save(tmp_path, [one(parameters={"a": "2"})], digest)
    assert code != EXIT_SUCCESS and "changed" in err and (tmp_path / FILE).read_bytes() == kept

def test_comments_need_consent(tmp_path):
    _project(tmp_path, [_case("c.1", "add")]); path = tmp_path / FILE
    path.write_text("# mine\n" + path.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    seen = show(tmp_path); assert seen["comments"] == 1
    assert save(tmp_path, [one(parameters={"a": "2"})], seen["digest"])[0] != EXIT_SUCCESS
    assert "# mine" in path.read_text(encoding="utf-8")
    assert save(tmp_path, [one(parameters={"a": "2"})], seen["digest"], "--discard-comments")[0] == EXIT_SUCCESS

def test_the_first_save_creates_the_file(tmp_path):
    _project(tmp_path, []); (tmp_path / FILE).unlink()
    assert show(tmp_path) == {"cases": [], "comments": 0, "digest": "", "file": FILE}
    assert save(tmp_path, [one(parameters={"a": "1"}, **{"return": "1"})], "")[0] == EXIT_SUCCESS
    assert len(show(tmp_path)["cases"]) == 1

@pytest.mark.parametrize("file", ["src/calc.c", "tests/calc.yaml", "../x.tests", "tests/../src/x.tests"])
def test_only_test_case_files_are_written(tmp_path, file):
    _project(tmp_path, [])
    assert save(tmp_path, [one()], "", file=file)[0] != EXIT_SUCCESS

def test_an_id_used_in_another_file_of_the_unit_is_refused(tmp_path):
    _project(tmp_path, [_case("c.1", "add")])
    code, _, err = save(tmp_path, [one(parameters={"a": "1"})], "", file="tests/more.tests")
    assert code != EXIT_SUCCESS and "c.1" in err and not (tmp_path / "tests/more.tests").exists()

@pytest.mark.parametrize("bad", [{"id": "c.1"}, one(oops="1"), one(parameters={"a": 1}), "text"])
def test_a_malformed_edit_is_refused(tmp_path, bad):
    _project(tmp_path, [_case("c.1", "add")])
    assert save(tmp_path, [bad], show(tmp_path)["digest"])[0] != EXIT_SUCCESS
```

Add one test that a case with a stub, a nested global path and a composite return is identical after a save that edits a different case.

- [ ] **Step 2: Run and see it fail:** `$PY -m pytest tests/cli/test_test_case_commands.py -q` → unknown command `test-case-show`
- [ ] **Step 3: Implement** the two handlers, registration and documentation. Check the digest before applying edits.
- [ ] **Step 4: Run** `$PY -m pytest tests/cli tests/api tests/core/test_user_docs.py -q` → all pass.
- [ ] **Step 5: Commit:** `test-case-show and test-case-save commands (#133)`

---

### Task 3: `test-case-form`

**Files:** Modify the same source and documentation files as Task 2; Test: same test file.

**Interfaces:**
- Consumes: `read_analysis_model`, `spell_type(type_ref, types)`, `resolve_global_exposures(unit, types)`, `scalar_kind(c_type, types)`, `MECHANISM_NOT_REACHABLE`.
- Produces: `ectt test-case-form --analysis A --unit U --function F`

```json
{"function": "add", "unit": "src/calc.c",
 "parameters": [{"name": "a", "type": "int"}],
 "globals": [{"name": "g_sum", "type": "int", "input": true, "expected": true, "why_not": ""}],
 "return": "int"}
```

- Parameters keep declaration order; globals are those the function accesses, sorted by name. `return` is `""` for `void`.
- `input` and `expected` say whether the harness can use the global. They follow `_unsupported_globals` in `src/ectt/gen/datacase.py`: static, not defined in the unit, type not recorded, or not a scalar → both false; `const` → only `input` false. `why_not` is the reason in words.
- A type that cannot be spelled gives `"type": "?"`; the column is still offered.
- An unknown unit or function, a failed unit, or a static function not exposed is refused by name.

- [ ] **Step 1: Write the failing tests.** Build the analysis as `_analysis` does in `tests/cli/test_scope_commands.py`, from this source:

```c
typedef struct { int len; } frame_t;
int g_sum; const int g_limit = 9; static int s_count; frame_t g_frame;
int add(int a, unsigned char b) { g_sum = a + b; s_count++; g_frame.len = 1; return g_sum > g_limit; }
void reset(void) { g_sum = 0; }
```

```python
def test_the_form_lists_what_a_case_of_the_function_can_hold(tmp_path):
    """verifies: TOOL-UIX-150"""
    form = _form(tmp_path, "add")
    assert form["parameters"] == [{"name": "a", "type": "int"}, {"name": "b", "type": "unsigned char"}]
    assert form["return"] == "int"
    usable = {g["name"]: (g["input"], g["expected"]) for g in form["globals"]}
    assert usable == {"g_frame": (False, False), "g_limit": (False, True), "g_sum": (True, True), "s_count": (False, False)}
    assert all(bool(g["why_not"]) == (not (g["input"] and g["expected"])) for g in form["globals"])

def test_a_void_function_has_no_return_column(tmp_path):
    form = _form(tmp_path, "reset")
    assert form["return"] == "" and form["parameters"] == []
```

Plus a parametrized refusal test for an unknown unit and an unknown function, asserting the name is in the message.

- [ ] **Step 2: Run and see it fail.**
- [ ] **Step 3: Implement.** Move the per-global rule out of `_unsupported_globals` into one function both callers use, so the form and the generator cannot disagree. Its refusal messages must not change.
- [ ] **Step 4: Run** `$PY -m pytest tests/cli tests/gen tests/core/test_user_docs.py -q` → all pass.
- [ ] **Step 5: Commit:** `test-case-form command: the columns of a function's cases (#133)`

---

### Task 4: Edit session without Qt

**Files:** Create `src/ectt/gui/caseeditor.py`; Test `tests/gui/test_case_editor_model.py`

**Interfaces:**
- Consumes: the three commands through `ectt.gui.engine.call`; `next_case_id`; `unit_key` from `ectt.rep.tree`.
- Produces:

```python
@dataclass(frozen=True)
class Column:
    section: str     # "parameters" | "globals" | "return" | "expected_globals"
    name: str        # "" for the return
    title: str       # e.g. "a (int)", "g_sum before (int)", "returns (int)", "g_sum after (int)"
    editable: bool
    why_not: str = ""

@dataclass
class CaseEditSession:
    root: str; analysis: str; unit: str; function: str; file: str
    columns: list[Column]
    error: str = ""

    @classmethod
    def open(cls, root: str, analysis: str, unit: str, function: str, file: str = "") -> CaseEditSession
    def rows(self) -> list[str]                       # case ids of this function, in display order
    def value(self, case_id: str, column: Column) -> str
    def set_value(self, case_id: str, column: Column, text: str) -> None
    def add(self) -> str                              # returns the new id
    def copy(self, case_id: str) -> str
    def remove(self, case_id: str) -> None
    def problems(self, case_id: str) -> list[str]     # shown, never blocks saving
    @property
    def dirty(self) -> bool
    def save(self, discard_comments: bool = False) -> str   # "" when saved, else why not
```

Rules:
- `file` empty means `tests/<unit_key(unit)>.tests`.
- A blank cell means "not given": blanking a stored value sends `null`; a cell that was always blank sends nothing.
- Setting a value back to what is stored makes the session clean again. Adding then removing a new case does too.
- Without an analysis file, columns come from the values the function's cases already hold, and `error` stays empty.
- Values with no editable column (nested paths, composite return, unusable globals) get a read-only column.
- After a failed save every edit is still there. After a good one the session holds what the command returned.
- `problems` reports a parameter with no value.

- [ ] **Step 1: Write the failing tests**

```python
def test_edit_save_and_reopen(tmp_path):
    """verifies: TOOL-UIX-150"""
    session = opened(tmp_path)                    # project with c.1: add(a=1) returns 1
    a = column(session, "parameters", "a")
    session.set_value("c.1", a, "7")
    assert session.dirty and session.save() == "" and not session.dirty
    assert opened(tmp_path, existing=True).value("c.1", a) == "7"

def test_setting_a_value_back_is_not_a_change(tmp_path): ...
    # "1" -> "7" -> "1": dirty is False

def test_blank_means_not_given(tmp_path):
    session = opened(tmp_path); returns = column(session, "return", "")
    session.set_value("c.1", returns, "")
    assert session.save() == ""
    assert load_test_cases_file(tmp_path / FILE).cases[0].expected.return_value is None

def test_a_missing_parameter_is_reported_but_can_be_saved(tmp_path):
    session = opened(tmp_path); new = session.add()
    assert new == "add.1" and "a" in session.problems(new)[0] and session.save() == ""

def test_a_refused_save_keeps_the_edits(tmp_path):
    session = opened(tmp_path); a = column(session, "parameters", "a")
    session.set_value("c.1", a, "7")
    save_test_cases_file(TestCasesFile(1, (_case("c.1", "add", a="8"),)), tmp_path / FILE)
    assert "changed" in session.save()
    assert session.dirty and session.value("c.1", a) == "7"

def test_a_unit_without_a_file_gets_one(tmp_path): ...
    # open with no .tests file, add(), save(): tests/<unit_key>.tests exists with one case

def test_nested_values_are_shown_read_only_and_kept(tmp_path): ...
    # case with g_frame.header.len "4": its column has editable False; editing "a" and saving keeps it

def test_add_then_remove_leaves_nothing_to_save(tmp_path): ...
def test_a_copy_carries_the_stubs(tmp_path): ...
def test_columns_come_from_the_cases_without_an_analysis(tmp_path): ...
```

The bodies marked `...` are fully described by their name and comment; write them in the style above.

- [ ] **Step 2: Run and see it fail:** `$PY -m pytest tests/gui/test_case_editor_model.py -q`
- [ ] **Step 3: Implement.** Keep the loaded cases and a separate map of changed cells; `value` reads the second over the first.
- [ ] **Step 4: Run again:** all pass.
- [ ] **Step 5: Commit:** `Edit session for test cases, without Qt (#133)`

---

### Task 5: The "Test cases" tab

**Files:** Create `src/ectt/gui/caseeditorpanel.py`; Modify `src/ectt/gui/treepanel.py`, `src/ectt/gui/window.py`, `src/ectt/core/text.py`, `docs/user/gui.md`; Test `tests/gui/test_case_editor_panel.py`

**Interfaces:**
- Consumes: Task 4; `TreePanel.selected()`, `TreePanel.loaded`, `Tree.root`, `Tree.analysis`.
- Produces: `CaseEditorPanel(QWidget)` with `table: QTableWidget`, `add_button`, `copy_button`, `remove_button`, `save_button`, `message: QLabel`, signal `saved = Signal()`, and:

```python
def open_function(self, tree: Tree, unit: str, function: str, file: str = "", case_id: str = "") -> bool
def confirm_leave(self) -> bool   # True: nothing unsaved, or the user saved or discarded it
```

- `TreePanel` gets `edit_button` ("Edit tests") and signal `edit_requested = Signal(object)` carrying the `Node`. It is enabled for a function or a case that is not hand-written C (`node.file` is empty or ends in `.tests`). `MainWindow` opens the tab with it.

Behaviour:
- First column is the id, read-only. Read-only cells carry `why_not` as a tooltip. A row with problems says so in words in a last "Notes" column, never by colour alone.
- Remove asks nothing; the file changes only on Save.
- Save on a file with comments asks first, naming how many would be lost. Cancel is the default button.
- `confirm_leave` offers Save, Discard and Cancel. It guards opening another function and closing the window; Cancel ignores the close event before any running process is stopped.
- After a save, the tree reloads and the edited case stays selected.
- Every widget has an accessible name.

- [ ] **Step 1: Write the failing tests**, with the `app` fixture and setup used in `tests/gui/test_window.py`; patch `QMessageBox.question` for the dialogs.

```python
def test_a_case_is_edited_from_the_tree_and_saved(app, tmp_path):
    """verifies: TOOL-UIX-150"""
    # select c.1 in the tree, click edit_button: the tab is current and its row is selected
    # type "7" into the "a" cell, click save_button
    # the .tests file holds a="7"; the tree reloaded; save_button is disabled again

def test_closing_with_unsaved_edits_asks(app, tmp_path, monkeypatch):
    # Cancel: the window stays open and the edit is still there
    # Discard: it closes and the file is unchanged

def test_comments_are_dropped_only_after_a_yes(app, tmp_path, monkeypatch):
    # Cancel: file bytes unchanged, tab still dirty. Yes: saved.

def test_a_refused_save_is_shown_and_nothing_is_lost(app, tmp_path):
    # change the file on disk, then Save: message says it changed, the cell still shows "7"

def test_a_hand_written_c_test_is_not_offered_for_editing(app, tmp_path): ...
def test_reloading_the_tree_keeps_unsaved_edits(app, tmp_path): ...
```

- [ ] **Step 2: Run and see it fail:** `$PY -m pytest tests/gui/test_case_editor_panel.py -q`
- [ ] **Step 3: Implement** the panel, the tree button and the window wiring.
- [ ] **Step 4: Document** the tab in `docs/user/gui.md`. Correct two sentences there that are out of date: "there is no test editor yet", and "The window runs no coverage" (`treemodel.py` adds `--coverage` when the environment asks for it).
- [ ] **Step 5: Run** `$PY -m pytest tests/gui tests/core -q` → all pass.
- [ ] **Step 6: Commit:** `Test cases tab: add, edit, copy and delete cases (#133)`

---

### Task 6: Prove it end to end and hand over

**Files:** Modify `tests/gui/test_case_editor_panel.py`; Create `docs/verification/WP-GUI-10-analysis.md` (same layout as `WP-TRC-05-analysis.md` there; no GUI package has one yet)

- [ ] **Step 1: Add the end-to-end test**, skipped without GCC as the neighbouring tests are: analyse a small unit, create a case in the editor, save it, run it from the tree, and assert one pass. Then edit the expected return to a wrong value, save, run, and assert one failure.
- [ ] **Step 2: Run the full gate.** These are independent, so run them at the same time:

```bash
$PY -m pytest -q -p no:cacheprovider > pytest.log 2>&1 &
$PY -m ruff check --no-cache src tests > ruff.log 2>&1 &
$PY -m mypy src > mypy.log 2>&1 &
$PY design/trace/plan_check.py > plan.log 2>&1 &
$PY design/trace/trace_check.py > trace.log 2>&1 &
wait; tail -n 3 pytest.log ruff.log mypy.log plan.log trace.log
```

Expected: no failures. Delete the logs afterwards; do not commit them.

- [ ] **Step 3: Try it in the real window** (`$PY -m ectt.gui`) in light and dark: add, copy, delete, save, close with unsaved edits. Take a screenshot of each theme.
- [ ] **Step 4: Write the verification note**, one line of evidence per acceptance criterion.
- [ ] **Step 5: Open a PR** that refers to #133 without closing it, post the evidence on #133, and move it to Review. The owner closes it.

## Not in this plan

- Type checks, enum pick lists and nested trees (#134), stubs (#135), ranges (#136), a C test editor (#137), undo, and pasting from a spreadsheet.
- Editing output-parameter expectations: the generator refuses them today (`unsupported_out_parameters`), so a column would create cases that cannot run.

## Decisions for the owner

1. Lift the 2026-12-11 deferral for #133, and accept or change the eight criteria.
2. Editing a case written by `atg` or `ai` keeps its recorded author and review state. Alternative: reset the review state on edit.
3. Case ids are chosen by the tool (`add.1`, `add.2`) and cannot be typed. Alternative: let the user name a case when creating it.
