"""Proposals: a change is first shown (before/after), then applied.

Standard library only. A proposal can hold several zones (e.g. after copying
one zone to others, or restoring a backup).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import secrets

from .messages import DEFAULT, day_name, describe_points, template
from .schedule import Schedule, diff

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
    restored: str = ""  # when the backup was made, for a proposal that restores one

    def summary(self, lang: str = DEFAULT) -> str:
        """Summary in a language, e.g. for Assist or the log."""
        if not self.changes:
            return template(lang, "no_changes")
        lines = []
        for change in self.changes:
            lines.append(f"{change.name}:")
            for day, (before, after) in change.days.items():
                lines.append(
                    f"  {day_name(lang, day)}: {describe_points(lang, before)}"
                    f" → {describe_points(lang, after)}"
                )
        return "\n".join(lines)

    def as_dict(self, lang: str = DEFAULT) -> dict:
        return {
            "id": self.id,
            "source": self.source,
            "summary": self.summary(lang),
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

    def add(self, changes: list[Change], source: str = "", restored: str = "") -> Proposal:
        """Keep only zones that really change."""
        self._expire()
        proposal = Proposal(
            id=secrets.token_hex(4),
            changes=[c for c in changes if c.days],
            created=self.now(),
            source=source,
            restored=restored,
        )
        self.items[proposal.id] = proposal
        return proposal

    def get(self, proposal_id: str) -> Proposal | None:
        self._expire()
        return self.items.get(proposal_id)

    def remove(self, proposal_id: str) -> None:
        self.items.pop(proposal_id, None)
