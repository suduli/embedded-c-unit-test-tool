# implements: TOOL-AIF-090, TOOL-AIF-160, TOOL-AIF-210
"""The append-only record of what AI was asked, what came back and who reviewed it (WP-AIF-05).

One canonical JSON object per line. Records are only ever appended: a review or a
validation is a new record that refers to the attempt, never a change to it.

Satisfies: TOOL-AIF-090, TOOL-AIF-160, TOOL-AIF-210.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any, ClassVar

from ectt.core.determinism import Clock, canonical_json
from ectt.core.fs import CoreError

__all__ = ["ProvenanceError", "ProvenanceLog"]


class ProvenanceError(CoreError):
    """The record cannot be read, or an entry would not be truthful."""

    category: ClassVar[str] = "ai"


class ProvenanceLog:
    # shortcut: one writer at a time and the file is re-read per query; lock and index it
    # if AI calls ever run concurrently or a log grows to thousands of entries.
    def __init__(self, path: Path, clock: Clock) -> None:
        self.path = path
        self.clock = clock

    def records(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        try:
            # Split on LF only: a recorded string may hold U+2028 and the like, unescaped.
            lines = self.path.read_text(encoding="utf-8").split("\n")
            return [json.loads(line) for line in lines if line]
        except ValueError as exc:
            raise ProvenanceError(
                f"AI provenance log '{self.path.name}' is damaged: {exc}", reason="damaged_log"
            ) from exc

    def append(self, record: Mapping[str, Any]) -> None:
        line = canonical_json(dict(record), indent=None).rstrip("\n") + "\n"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)

    def attempt(self, request_id: str) -> dict[str, Any]:
        for record in self.records():
            if record["type"] == "attempt" and record["request_id"] == request_id:
                return record
        raise ProvenanceError(f"no AI attempt '{request_id}' is recorded", reason="unknown_attempt")

    def review(self, request_id: str, reviewer: str) -> None:
        """Record that an identified user reviewed an artifact the gate accepted."""
        if not reviewer.strip():
            raise ProvenanceError("a review needs the reviewer's identity", reason="no_reviewer")
        self.attempt(request_id)  # an unknown id is named as such
        if not any(
            r["type"] == "validation"
            and r["request_id"] == request_id
            and r["disposition"] == "accepted"
            for r in self.records()
        ):
            raise ProvenanceError(
                f"AI attempt '{request_id}' has no accepted artifact to review",
                reason="nothing_to_review",
            )
        self.append(
            {
                "type": "review",
                "request_id": request_id,
                "reviewer": reviewer,
                "reviewed_at": self.clock.isoformat(),
            }
        )

    def review_state(self, request_id: str) -> str:
        reviewed = any(
            r["type"] == "review" and r["request_id"] == request_id for r in self.records()
        )
        return "reviewed" if reviewed else "unreviewed"

    def counts(self) -> dict[str, int]:
        """Accepted and rejected artifacts, so the acceptance rate is visible."""
        counts = {"accepted": 0, "rejected": 0}
        for record in self.records():
            if record["type"] == "validation":
                counts[record["disposition"]] += 1
        return counts
