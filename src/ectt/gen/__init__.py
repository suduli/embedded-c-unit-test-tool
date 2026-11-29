"""ECTT Harness Generation.

Provides the framework-agnostic harness generation core: UUT selection from an
analysis model, exposure of non-static functions, global access records, and
per-test setup/teardown hooks.
"""

from ectt.gen.backends import (
    CMOCKA_BACKEND_ID,
    GTEST_BACKEND_ID,
    UNITY_BACKEND_ID,
    BackendRegistry,
    CppConstructInOutputError,
    DuplicateBackendError,
    FrameworkBackend,
    FrameworkBackendError,
    UnknownBackendError,
    register_framework_builtins,
    register_gtest_backend,
    render_framework_test,
)
from ectt.gen.callwrap import (
    CALL_WRAP_MARKER,
    CallWrapPlan,
    CallWrapSeam,
    NotInternalCalleeError,
    plan_call_wraps,
    render_call_wrap_seam,
)
from ectt.gen.errors import (
    AmbiguousUnitError,
    CallWrapSourceError,
    GenError,
    NoUnitError,
    UnitNotParsedError,
    UnknownUnitError,
)
from ectt.gen.exposure import (
    STATIC_EXPOSURE_MARKER,
    STUB_REQUIRED_MARKER,
    IntegrationHarness,
    IntegrationScopeTooSmallError,
    generate_integration_harness,
    generate_with_statics,
)
from ectt.gen.globals import (
    MECHANISM_EXTERN_DECLARATION,
    MECHANISM_NOT_REACHABLE,
    MECHANISM_SOURCE_INCLUSION,
    REASON_TYPE_NOT_RECORDED,
    GlobalExposure,
    render_global_exposure_block,
    resolve_global_exposures,
    spell_type,
)
from ectt.gen.harness import (
    UNRESOLVED_TYPE_MARKER,
    ExposedFunction,
    ExposedVariable,
    GeneratedHarness,
    HarnessGenerator,
)
from ectt.gen.linkclosure import (
    RESOLVED_BY_STUB,
    RESOLVED_BY_USER_LINKAGE,
    LinkClosureReport,
    LinkResolution,
    UnresolvedReferenceError,
    assert_closed,
    resolve_link_closure,
)
from ectt.gen.regen import (
    STATUS_CONFLICT,
    STATUS_PRESERVED,
    HarnessRegenerationConflictError,
    HarnessStaleness,
    RegenerationResult,
    TestInterfaceBinding,
    apply_regeneration,
    check_harness_staleness,
    check_test_case_staleness,
    regenerate,
)
from ectt.gen.stubctl import (
    JOURNAL_CAPACITY_MACRO,
    ORDER_CAPACITY_MACRO,
    STUB_MODES,
    UNSUPPORTED_MARKER,
    ProgrammableStubUnit,
    generate_programmable_stubs,
    out_parameter_names,
    render_stub_expectations,
    render_stub_setup,
)
from ectt.gen.stubregen import (
    STUB_BODY_REGION_PREFIX,
    UNSUPPORTED_CONSTRUCT_MARKER,
    StubResyncResult,
    UnsupportedConstruct,
    extract_user_body,
    flag_unsupported_constructs,
    render_stub_output,
    resync_stub,
    stub_with_user_region,
)
from ectt.gen.stubs import (
    STUB_MARKER,
    DuplicateStubError,
    FunctionSignature,
    Stub,
    StubUnit,
    generate_stubs,
)
from ectt.gen.stubscope import (
    POINTER_TARGET_MARKER,
    STDLIB_FUNCTIONS,
    StubPlan,
    UnknownStubReferenceError,
    build_stub_plan,
)
from ectt.gen.testbody import (
    GENERATED_FILE_TOKEN,
    STATE_RESET_REGISTRATION_NAME,
    CaseSections,
    StubbedCase,
    TestCaseRender,
    case_render,
    render_back_end_sections,
    render_case_functions,
    render_harness_interface_header,
    render_state_reset_registration,
)

__all__ = [
    # Call wrapping (WP-GEN-11)
    "CALL_WRAP_MARKER",
    "CallWrapPlan",
    "CallWrapSeam",
    "CallWrapSourceError",
    "NotInternalCalleeError",
    "plan_call_wraps",
    "render_call_wrap_seam",
    "JOURNAL_CAPACITY_MACRO",
    "ORDER_CAPACITY_MACRO",
    "STUB_MODES",
    "UNSUPPORTED_MARKER",
    "ProgrammableStubUnit",
    "generate_programmable_stubs",
    "out_parameter_names",
    "render_stub_expectations",
    "render_stub_setup",
    # Type-resolved global exposure (HAR-040)
    "MECHANISM_EXTERN_DECLARATION",
    "MECHANISM_NOT_REACHABLE",
    "MECHANISM_SOURCE_INCLUSION",
    "REASON_TYPE_NOT_RECORDED",
    "GlobalExposure",
    "render_global_exposure_block",
    "resolve_global_exposures",
    "spell_type",
    # Per-case test bodies (A2)
    "GENERATED_FILE_TOKEN",
    "STATE_RESET_REGISTRATION_NAME",
    "CaseSections",
    "StubbedCase",
    "TestCaseRender",
    "case_render",
    "render_back_end_sections",
    "render_case_functions",
    "render_harness_interface_header",
    "render_state_reset_registration",
    # Errors
    "GenError",
    "NoUnitError",
    "AmbiguousUnitError",
    "UnknownUnitError",
    "UnitNotParsedError",
    # Harness core
    "UNRESOLVED_TYPE_MARKER",
    "ExposedFunction",
    "ExposedVariable",
    "GeneratedHarness",
    "HarnessGenerator",
    # Framework back-ends (WP-GEN-02)
    "UNITY_BACKEND_ID",
    "CMOCKA_BACKEND_ID",
    "FrameworkBackendError",
    "CppConstructInOutputError",
    "UnknownBackendError",
    "DuplicateBackendError",
    "FrameworkBackend",
    "BackendRegistry",
    "register_framework_builtins",
    "render_framework_test",
    # Regeneration contract (WP-GEN-04)
    "STATUS_PRESERVED",
    "STATUS_CONFLICT",
    "HarnessRegenerationConflictError",
    "HarnessStaleness",
    "RegenerationResult",
    "TestInterfaceBinding",
    "apply_regeneration",
    "check_harness_staleness",
    "check_test_case_staleness",
    "regenerate",
    # Static exposure & integration harness (WP-GEN-03)
    "STATIC_EXPOSURE_MARKER",
    "STUB_REQUIRED_MARKER",
    "IntegrationHarness",
    "IntegrationScopeTooSmallError",
    "generate_integration_harness",
    "generate_with_statics",
    # Stub generation core (WP-GEN-06)
    "STUB_MARKER",
    "DuplicateStubError",
    "FunctionSignature",
    "Stub",
    "StubUnit",
    "generate_stubs",
    # Link closure (WP-GEN-05)
    "RESOLVED_BY_STUB",
    "RESOLVED_BY_USER_LINKAGE",
    "LinkClosureReport",
    "LinkResolution",
    "UnresolvedReferenceError",
    "assert_closed",
    "resolve_link_closure",
    # Stub scope control (WP-GEN-08)
    "STDLIB_FUNCTIONS",
    "POINTER_TARGET_MARKER",
    "StubPlan",
    "UnknownStubReferenceError",
    "build_stub_plan",
    # Stub regeneration & flagging (WP-GEN-09)
    "STUB_BODY_REGION_PREFIX",
    "UNSUPPORTED_CONSTRUCT_MARKER",
    "StubResyncResult",
    "UnsupportedConstruct",
    "extract_user_body",
    "flag_unsupported_constructs",
    "render_stub_output",
    "resync_stub",
    "stub_with_user_region",
]
