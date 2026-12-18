import json

import pytest

from ectt.cov import read_gcov_document
from tests.cli.test_build_run import PASSING, _build_run, _write_tests
from tests.cli.test_build_run import project as project_fixture

project = project_fixture


def test_build_run_collects_real_gcov_and_replaces_previous(project):
    _write_tests(project, PASSING)
    code, out, err = _build_run(project, '--coverage')
    assert code == 0, err + out
    report = json.loads(out)
    assert report['coverage']['status'] == 'measured'
    path = project / 'build out' / 'ectt-coverage.gcov.json'
    doc = read_gcov_document(path.read_bytes())
    assert any(f.file.endswith('calc.c') and f.lines and f.functions for f in doc.files)
    assert report['coverage']['gcc_version']
    assert _build_run(project)[0] == 0
    assert not path.exists()


def test_collection_failure_keeps_test_results(project, monkeypatch):
    from ectt.bld import hostcoverage
    _write_tests(project, PASSING)
    monkeypatch.setattr(hostcoverage, 'collect', lambda *a: (_ for _ in ()).throw(ValueError('gcov failed')))
    code, out, err = _build_run(project, '--coverage')
    report = json.loads(out)
    assert code == 1, err + out
    assert report['outcome'] == 'pass'
    assert report['result_set']['results']
    assert report['coverage']['status'] == 'error'
    assert not (project / 'build out' / 'ectt-coverage.gcov.json').exists()

@pytest.mark.parametrize('problem', ['missing', 'timeout', 'mismatch'])
def test_probe_errors_are_explicit(tmp_path, monkeypatch, problem):
    import subprocess
    from types import SimpleNamespace

    from ectt.bld import hostcoverage
    def invoke(command, **kwargs):
        if problem == 'missing':
            raise FileNotFoundError('tool missing')
        if problem == 'timeout':
            raise subprocess.TimeoutExpired(command, 30)
        return SimpleNamespace(returncode=0, stdout='14.2.0' if command[0] == 'gcc' else 'gcov 13.2.0', stderr='')
    monkeypatch.setattr(hostcoverage.subprocess, 'run', invoke)
    with pytest.raises(ValueError):
        hostcoverage.probe(tmp_path)


def test_old_gcc_keeps_line_and_branch_flags(tmp_path, monkeypatch):
    from ectt.bld import hostcoverage
    monkeypatch.setattr(hostcoverage, '_invoke', lambda command, cwd: '13.2.0' if command[0] == 'gcc' else 'gcov 13.2.0')
    evidence = hostcoverage.probe(tmp_path)
    assert evidence['mcdc_available'] is False
    assert evidence['mcdc_reason'] == 'mcdc_not_available'
    assert hostcoverage.flags(evidence) == ('--coverage',)


def test_no_profiles_are_an_error(tmp_path):
    from ectt.bld import hostcoverage
    with pytest.raises(ValueError, match='no coverage profile'):
        hostcoverage.collect(tmp_path, {'mcdc_available': True})


def test_real_coverage_is_discovered_by_tree_and_annotation(project):
    from ectt.prj.environments import (
        ENVIRONMENT_FRAMEWORKS,
        Environment,
        create_environment,
    )
    from ectt.prj.project import Project
    from ectt.rep.tree import build_tree, unit_annotation
    from tests.cli.test_build_run import _cli
    _write_tests(project, PASSING)
    root = project / 'my project'
    prj = Project.create(root, name='calc', source_roots=['src'])
    create_environment(prj, Environment('host', 'gcc', 'host', ENVIRONMENT_FRAMEWORKS[0], sources=('src/calc.c',)))
    output = root / 'build/ectt/host/results/run'
    code, out, err = _cli('build-run', '--root', str(root), '--unit', 'src/calc.c',
        '--harness', str(project / 'gen/calc'), '--output', str(output),
        '--sources', '["src/offset.c"]', '--cflags', '["-DOFFSET=7"]', '--coverage')
    assert code == 0, err + out
    tree, problems = build_tree(prj)
    unit = next(n for n in tree.walk() if n.kind == 'unit')
    assert unit.total > 0 and unit.covered > 0, problems
    annotation = unit_annotation(prj, 'host', 'src/calc.c')
    assert annotation.measured and annotation.lines


def test_new_failed_build_cannot_reuse_previous_coverage(project):
    _write_tests(project, PASSING)
    assert _build_run(project, '--coverage')[0] == 0
    _write_tests(project, 'void ectt_test_broken(void) { missing_symbol(); }\n')
    code, out, _ = _build_run(project, '--coverage')
    assert code == 1
    assert json.loads(out)['coverage']['status'] == 'not_published'
    assert not (project / 'build out/ectt-coverage.gcov.json').exists()

@pytest.mark.parametrize('gcc,gcov', [('14.2.0', ''), ('', 'gcov 14.2.0'), ('garbage', 'gcov 14.2.0'), ('14.2.0', 'garbage')])
def test_malformed_versions_preserve_cli_results(project, monkeypatch, gcc, gcov):
    from ectt.bld import hostcoverage
    _write_tests(project, PASSING)
    monkeypatch.setattr(hostcoverage, '_invoke', lambda command, cwd: gcc if command[0] == 'gcc' else gcov)
    code, out, err = _build_run(project, '--coverage')
    report = json.loads(out)
    assert code == 1, err + out
    assert report['outcome'] == 'pass'
    assert report['result_set']['results']
    assert report['coverage']['status'] == 'error'
    assert 'version' in report['coverage']['reason']
