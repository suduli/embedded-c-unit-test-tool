"""Call wrapping of intra-unit calls (WP-GEN-11).

Intercepting calls the UUT makes to functions it defines itself — call
wrapping — without modifying user source. The seam makes each wrapped callee a
weak symbol before including the UUT source, so a strong definition in another
translation unit replaces it at link time; with none, the real body runs.

A ``static`` callee has no symbol to replace. For it the seam includes a
generated copy of the source in which the ``static``/``inline`` keywords of
that function are blanked (line numbers kept, ``#line`` pointing back at the
original). Needs ``#pragma weak`` and ``__typeof__``.

Satisfies: TOOL-STB-090.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

from ectt.gen.declscan import INLINE_KEYWORDS, find_declarations
from ectt.gen.errors import CallWrapSourceError, GenError

__all__ = [
    "CALL_WRAP_COPY_MARKER",
    "CALL_WRAP_MARKER",
    "CallWrapPlan",
    "CallWrapSeam",
    "NotInternalCalleeError",
    "plan_call_wraps",
    "render_call_wrap_seam",
]

CALL_WRAP_MARKER = "ectt:call-wrap"
CALL_WRAP_COPY_MARKER = "ectt:call-wrap-copy"


class NotInternalCalleeError(GenError):
    """Raised when a wrap request names a callee the UUT does not define itself."""

    def __init__(self, message: str, *, reason: str = "not_internal_callee") -> None:
        super().__init__(message, reason=reason)


@dataclass(frozen=True)
class CallWrapPlan:
    """Which intra-unit callees are wrapped, and which of those are static."""

    internal_callees: tuple[str, ...]
    wrapped: tuple[str, ...]
    static_wrapped: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, list[str]]:
        """Canonical, JSON-safe mapping (deterministic key order)."""
        return {
            "internal_callees": list(self.internal_callees),
            "wrapped": list(self.wrapped),
            "static_wrapped": list(self.static_wrapped),
        }


@dataclass(frozen=True)
class CallWrapSeam:
    """The generated seam text, plus the source copy a static wrap needs.

    ``copy_name``/``copy_text`` are ``None`` unless a static callee is wrapped.
    The copy is written beside the seam. Because it does not sit beside the
    original, the original's directory must be on the quoted include path.
    """

    source: str
    copy_name: str | None = None
    copy_text: str | None = None


def plan_call_wraps(
    internal_callees: tuple[str, ...],
    wrap_requests: tuple[str, ...],
    *,
    static_functions: tuple[str, ...],
) -> CallWrapPlan:
    """Plan call wraps for intra-unit callees.

    ``internal_callees`` lists the functions the UUT defines and calls within
    itself (the analyzer's internal call classification); ``wrap_requests``
    selects the subset to wrap. A request outside that set is a named error.
    ``static_functions`` names the unit's functions with internal linkage.
    """
    known = set(internal_callees)
    for request in wrap_requests:
        if request not in known:
            raise NotInternalCalleeError(
                f"'{request}' is not defined within the UUT itself; call wrapping "
                f"applies only to intra-unit callees"
            )
    wrapped = tuple(sorted(set(wrap_requests)))
    statics = set(static_functions)
    return CallWrapPlan(
        internal_callees=tuple(sorted(set(internal_callees))),
        wrapped=wrapped,
        static_wrapped=tuple(name for name in wrapped if name in statics),
    )


def render_call_wrap_seam(
    plan: CallWrapPlan,
    uut_source: str = "uut.c",
    *,
    source_text: str,
) -> CallWrapSeam:
    """Render the harness-layer seam that lets wrapped callees be replaced.

    ``uut_source`` is the analysis model's unit path: coverage of the build is
    recorded under it. ``source_text`` is that file's content; it is only read.
    Raises :class:`CallWrapSourceError` where interception cannot be guaranteed.
    """
    if not plan.wrapped:
        return CallWrapSeam("")
    path = uut_source.replace("\\", "/")
    text = source_text.removeprefix("\ufeff")
    declarations = find_declarations(text, plan.wrapped)
    blanked: list[tuple[int, int]] = []
    removed: dict[str, set[str]] = {}  # copied function -> keywords blanked
    for name in plan.wrapped:
        found = declarations[name]
        words = {word for decl in found for word, _, _ in decl.keywords}
        if name not in plan.static_wrapped:
            if words & INLINE_KEYWORDS:
                raise CallWrapSourceError(
                    f"'{name}' is an inline function with external linkage; its "
                    f"calls would still reach the original body",
                    reason="external_inline",
                )
            continue
        if "static" not in words or not any(decl.is_definition for decl in found):
            raise CallWrapSourceError(
                f"cannot locate a 'static' definition of '{name}' spelled out in "
                f"{path}; a storage class hidden in a macro or a definition in a "
                f"header cannot be wrapped",
                reason="static_not_located",
            )
        if any(decl.shared for decl in found):
            raise CallWrapSourceError(
                f"'{name}' shares a declaration with other declarators",
                reason="shared_declaration",
            )
        blanked.extend((start, end) for decl in found for _, start, end in decl.keywords)
        removed[name] = words

    copy_name: str | None = None
    copy_text: str | None = None
    markers: list[str] = []
    if plan.static_wrapped:
        chars = list(text)
        for start, end in blanked:
            chars[start:end] = " " * (end - start)
        copy_name = f"{PurePosixPath(path).stem}_ectt_wrap.c"
        # Certification evidence: say which functions are not tested as delivered.
        markers = [
            f"/* {CALL_WRAP_COPY_MARKER}: {name} is tested from {copy_name}, a "
            f"modified copy of {path} (removed: {', '.join(sorted(words))}) */"
            for name, words in removed.items()
        ]
        copy_text = "\n".join([*markers, f'#line 1 "{path}"', ""]) + "".join(chars)

    lines = [
        f"/* {CALL_WRAP_MARKER}: intra-unit call wrapping (generated seam). */",
        "/* A strong definition of a wrapped function in another translation unit",
        "   replaces it; user source is never modified. */",
        *markers,
    ]
    lines.extend(f"#pragma weak {name}" for name in plan.wrapped)
    lines.append(f'#include "{copy_name or path}"')
    # A static the scan missed would ignore the pragma without a diagnostic;
    # redeclaring it weak makes the compiler refuse it instead.
    lines.append("/* Compile error here means the calls would not be intercepted. */")
    lines.extend(
        f"__typeof__({name}) {name} __attribute__((__weak__));" for name in plan.wrapped
    )
    return CallWrapSeam("\n".join(lines) + "\n", copy_name, copy_text)
