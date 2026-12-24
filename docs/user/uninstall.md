<!--
SPDX-License-Identifier: Apache-2.0
-->

# DRAFT: Uninstallation

> **Status: DRAFT** - the final wording is the owner's decision.

ectt is installed with pip from a checkout of the repository (see
[installation](installation.md)). A release archive or installer is
**not yet available**, so there is no system-wide uninstaller to run.

Close the ectt window and let any running command finish before you start.

## Remove a virtual environment installation

This removes ectt and everything pip installed with it. Leave the environment
(`deactivate`) if it is active, then delete its directory. For the `.venv` in
the installation instructions, from the checkout:

```
Remove-Item -Recurse -Force .venv     # Windows PowerShell
rm -rf .venv                          # POSIX shell
```

## Remove ectt from an environment you keep

With that environment's Python:

```
python -m pip uninstall ectt
```

pip leaves the dependencies behind. Remove the ones nothing else in that
environment uses:

- `PyYAML` and `libclang`, installed with ectt;
- `PySide6`, if you installed the `gui` extra, and the `PySide6_*` and
  `shiboken6` packages that came with it;
- `Pygments`, if the `gui` extra you installed brought it in;
- `keyring` and the packages it brought in, if you installed a `credentials`
  extra;
- if you installed the `dev` extra: `pytest`, `pytest-cov`, `jsonschema`,
  `ruff`, `mypy`, `types-PyYAML` and the packages those brought in.

`python -m pip list` shows what is still installed, and
`python -m pip show <name>` shows what still requires a package.

## Remove the checkout

Uninstalling does not touch the checkout. Installing writes files into it
(`src/ectt.egg-info`, `__pycache__` folders, and `build/` for a non-editable
install), and deleting the checkout removes them. **First move out any project,
report or other file of yours that you saved inside it.**

If you built a container image from `docker/Dockerfile.ci`, remove it with
`docker image rm` and the tag you gave it.

## User data left in place

Removing ectt does not delete your own files. They stay until you delete them:

- project folders: the ectt.project file and what is kept beside it, such as
  `environments/`, `scopes/`, `tests/` and the output root (`build/ectt` by
  default), and your C source;
- analysis files, harnesses, results, reports and archives that you wrote to
  other places;
- the window's own settings (theme, reduced motion and layout), one INI file:
  `%APPDATA%\ectt\gui.ini` on Windows, `~/.config/ectt/gui.ini` elsewhere
  (under `$XDG_CONFIG_HOME` when that is set). Delete the `ectt` folder if
  nothing else is in it;
- pip's download cache, which pip shares between all projects.

## Temporary files

These can remain in the system temporary folder, and can be deleted when no
ectt process is running:

- `.ectt-coverage-*`, if a coverage run was killed (it can also be left in that
  run's output folder);
- `ectt_cmake_scratch_*`, if you used the Python API to generate a compilation
  database with CMake without giving a build directory.
