# implements: TOOL-ING-080
"""Import of Keil uVision, IAR EW and Eclipse/STM32CubeIDE project files.

The fixtures are small hand-written files that follow the structure of ST's
STM32CubeF4 template projects.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ectt.ing import (
    IdeProjectError,
    import_eclipse_project,
    import_iar_project,
    import_keil_project,
)


def _keil_target(name: str, *, groups: str, ac6: str = "1") -> str:
    return f"""<Target><TargetName>{name}</TargetName><uAC6>{ac6}</uAC6><TargetOption><TargetArmAds><Cads>
<VariousControls><MiscControls></MiscControls><Define>USE_HAL, CHIP=1</Define><Undefine></Undefine>
<IncludePath>..\\Inc;..\\..\\Drivers\\Inc</IncludePath></VariousControls></Cads></TargetArmAds></TargetOption>
<Groups>{groups}</Groups></Target>"""


_KEIL_GROUPS = """<Group><GroupName>User</GroupName><Files>
<File><FileName>main.c</FileName><FileType>1</FileType><FilePath>..\\Src\\main.c</FilePath></File>
<File><FileName>startup.s</FileName><FileType>2</FileType><FilePath>startup.s</FilePath></File>
<File><FileName>off.c</FileName><FileType>1</FileType><FilePath>..\\Src\\off.c</FilePath>
<FileOption><CommonProperty><IncludeInBuild>0</IncludeInBuild></CommonProperty></FileOption></File>
</Files></Group>"""


def _keil(tmp_path: Path, *targets: str) -> Path:
    path = tmp_path / "Project.uvprojx"
    path.write_text(f"<?xml version='1.0'?><Project><Targets>{''.join(targets)}</Targets></Project>", encoding="utf-8")
    return path


def test_keil_import_takes_c_files_defines_and_includes(tmp_path: Path) -> None:
    database = import_keil_project(_keil(tmp_path, _keil_target("Nucleo", groups=_KEIL_GROUPS)))
    (unit,) = database.translation_units
    assert unit.source_path == "../Src/main.c"
    assert unit.working_directory == tmp_path.resolve().as_posix()
    assert unit.include_paths == ("../Inc", "../../Drivers/Inc")
    assert unit.preprocessor_definitions == ("USE_HAL", "CHIP=1")
    assert unit.compiler == "armclang"
    assert unit.arguments == ("-I../Inc", "-I../../Drivers/Inc", "-DUSE_HAL", "-DCHIP=1", "../Src/main.c")
    assert database.build_tag == "Nucleo"


def test_keil_with_several_targets_needs_a_choice(tmp_path: Path) -> None:
    path = _keil(tmp_path, _keil_target("A", groups=_KEIL_GROUPS), _keil_target("B", groups=_KEIL_GROUPS, ac6="0"))
    with pytest.raises(IdeProjectError) as caught:
        import_keil_project(path)
    assert caught.value.reason == "configuration_required"
    assert import_keil_project(path, target="B").translation_units[0].compiler == "armcc"
    with pytest.raises(IdeProjectError) as missing:
        import_keil_project(path, target="C")
    assert missing.value.reason == "unknown_configuration"


def test_keil_per_file_options_are_refused_not_dropped(tmp_path: Path) -> None:
    groups = _KEIL_GROUPS.replace(
        "<IncludeInBuild>0</IncludeInBuild></CommonProperty>",
        "<IncludeInBuild>1</IncludeInBuild></CommonProperty><FileArmAds><Cads><VariousControls>"
        "<Define>EXTRA</Define></VariousControls></Cads></FileArmAds>",
    )
    with pytest.raises(IdeProjectError) as caught:
        import_keil_project(_keil(tmp_path, _keil_target("A", groups=groups)))
    assert caught.value.reason == "unsupported_override"
    assert "off.c" in str(caught.value)


def _iar(tmp_path: Path, *, files: str, include: str = "$PROJ_DIR$\\..\\Inc") -> Path:
    path = tmp_path / "Project.ewp"
    path.write_text(
        f"""<?xml version="1.0"?><project><fileVersion>3</fileVersion>
<configuration><name>Debug</name><settings><name>ICCARM</name><data>
<option><name>CCDefines</name><state>USE_HAL</state><state>CHIP=1</state></option>
<option><name>CCIncludePath2</name><state>{include}</state><state></state></option>
</data></settings></configuration>{files}</project>""",
        encoding="utf-8",
    )
    return path


_IAR_FILES = """<group><name>User</name><file><name>$PROJ_DIR$\\..\\Src\\main.c</name></file>
<file><name>$PROJ_DIR$\\startup.s</name></file>
<file><name>$PROJ_DIR$\\off.c</name><excluded><configuration>Debug</configuration></excluded></file>
<group><name>Gone</name><excluded><configuration>Debug</configuration></excluded>
<file><name>$PROJ_DIR$\\gone.c</name></file></group></group>"""


def test_iar_import_honours_exclusions(tmp_path: Path) -> None:
    database = import_iar_project(_iar(tmp_path, files=_IAR_FILES))
    (unit,) = database.translation_units
    assert unit.source_path == "../Src/main.c"
    assert unit.include_paths == ("../Inc",)
    assert unit.preprocessor_definitions == ("USE_HAL", "CHIP=1")
    assert unit.compiler == "iccarm"


def test_iar_unknown_variable_is_refused(tmp_path: Path) -> None:
    with pytest.raises(IdeProjectError) as caught:
        import_iar_project(_iar(tmp_path, files=_IAR_FILES, include="$TOOLKIT_DIR$\\inc"))
    assert caught.value.reason == "unresolved_variable"


def test_iar_per_file_configuration_is_refused(tmp_path: Path) -> None:
    files = "<file><name>$PROJ_DIR$\\a.c</name><configuration><name>Debug</name></configuration></file>"
    with pytest.raises(IdeProjectError) as caught:
        import_iar_project(_iar(tmp_path, files=files))
    assert caught.value.reason == "unsupported_override"


def _eclipse(tmp_path: Path, *, location: str = "PARENT-1-PROJECT_LOC/Src/main.c", extra: str = "") -> Path:
    project = tmp_path / "ide"
    project.mkdir()
    configurations = "".join(
        f"""<cconfiguration><storageModule><configuration name="{name}">
<folderInfo resourcePath=""><toolChain><tool superClass="x.tool.c.compiler">
<option superClass="x.tool.c.compiler.option.definedsymbols"><listOptionValue value="{name.upper()}"/></option>
<option superClass="x.tool.c.compiler.option.includepaths"><listOptionValue value="../../Inc"/></option>
</tool></toolChain></folderInfo>{extra}</configuration></storageModule></cconfiguration>"""
        for name in ("Debug", "Release")
    )
    (project / ".cproject").write_text(f"<?xml version='1.0'?><cproject>{configurations}</cproject>", encoding="utf-8")
    (project / ".project").write_text(
        f"""<?xml version='1.0'?><projectDescription><linkedResources>
<link><name>User/main.c</name><type>1</type><locationURI>{location}</locationURI></link>
<link><name>Doc/readme.txt</name><type>1</type><locationURI>PARENT-1-PROJECT_LOC/readme.txt</locationURI></link>
</linkedResources></projectDescription>""",
        encoding="utf-8",
    )
    (project / "syscalls.c").write_text("int x;\n", encoding="utf-8")
    (project / "Debug").mkdir()
    (project / "Debug" / "generated.c").write_text("int y;\n", encoding="utf-8")
    return project


def test_eclipse_import_reads_links_and_local_sources(tmp_path: Path) -> None:
    database = import_eclipse_project(_eclipse(tmp_path), configuration="Debug")
    assert [u.source_path for u in database.translation_units] == ["../Src/main.c", "syscalls.c"]
    unit = database.translation_units[0]
    # Include paths are written relative to the build directory in the file.
    assert unit.include_paths == ("../Inc",)
    assert unit.preprocessor_definitions == ("DEBUG",)
    assert unit.compiler == "arm-none-eabi-gcc"


def test_eclipse_needs_a_configuration_when_there_are_two(tmp_path: Path) -> None:
    with pytest.raises(IdeProjectError) as caught:
        import_eclipse_project(_eclipse(tmp_path))
    assert caught.value.reason == "configuration_required"


def test_eclipse_unknown_location_variable_is_refused(tmp_path: Path) -> None:
    with pytest.raises(IdeProjectError) as caught:
        import_eclipse_project(_eclipse(tmp_path, location="SDK_ROOT/main.c"), configuration="Debug")
    assert caught.value.reason == "unresolved_variable"


def test_eclipse_per_resource_options_are_refused(tmp_path: Path) -> None:
    with pytest.raises(IdeProjectError) as caught:
        import_eclipse_project(_eclipse(tmp_path, extra='<fileInfo resourcePath="User/main.c"/>'), configuration="Debug")
    assert caught.value.reason == "unsupported_override"


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("<Project>", "invalid_xml"),
        ("<?xml version='1.0'?><!DOCTYPE p [<!ENTITY a 'b'>]><Project/>", "invalid_xml"),
    ],
)
def test_unreadable_xml_is_a_named_error(tmp_path: Path, content: str, reason: str) -> None:
    path = tmp_path / "bad.uvprojx"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(IdeProjectError) as caught:
        import_keil_project(path)
    assert caught.value.reason == reason


def test_a_missing_file_is_a_named_error(tmp_path: Path) -> None:
    with pytest.raises(IdeProjectError) as caught:
        import_iar_project(tmp_path / "none.ewp")
    assert caught.value.reason == "project_file_not_found"
