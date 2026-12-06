"""Proposals: a change is first shown (before/after), then applied.

Standard library only. A proposal can hold several zones (e.g. after copying
one zone to others, or restoring a backup).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import secrets

from .schedule import DAY_NAMES_NL, Schedule, describe_points, diff

LIFETIME = timedelta(minutes=30)


@dataclass
class Change:
    zone_id: str
    name: str
    before: Schedule
    after: Schedule

    @property
    def days(self) -> dict[str, tuple[list, list]]:
        return diff(self.before, self.after)


@dataclass
class Proposal:
    id: str
    changes: list[Change]
    created: datetime
    source: str = ""

    def summary(self) -> str:
        """Dutch summary, e.g. for Assist or the log."""
        if not self.changes:
            return "Geen wijzigingen."
        lines = []
        for change in self.changes:
            lines.append(f"{change.name}:")
            for day, (before, after) in change.days.items():
                lines.append(
                    f"  {DAY_NAMES_NL[day]}: {describe_points(before)} → {describe_points(after)}"
                )
        return "\n".join(lines)

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "source": self.source,
            "summary": self.summary(),
            "changes": [
                {
                    "zone_id": c.zone_id,
                    "name": c.name,
                    "days": {day: {"before": b, "after": a} for day, (b, a) in c.days.items()},
                }
                for c in self.changes
            ],
        }


@dataclass
class Proposals:
    """Open proposals, in memory. They expire after 30 minutes."""

    items: dict[str, Proposal] = field(default_factory=dict)

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc)

    def _expire(self) -> None:
        limit = self.now() - LIFETIME
        for key in [k for k, p in self.items.items() if p.created < limit]:
            del self.items[key]

    def add(self, changes: list[Change], source: str = "") -> Proposal:
        """Keep only zones that really change."""
        self._expire()
        proposal = Proposal(
            id=secrets.token_hex(4),
            changes=[c for c in changes if c.days],
            created=self.now(),
            source=source,
        )
        self.items[proposal.id] = proposal
        return proposal

    def get(self, proposal_id: str) -> Proposal | None:
        self._expire()
        return self.items.get(proposal_id)

    def remove(self, proposal_id: str) -> None:
        self.items.pop(proposal_id, None)
