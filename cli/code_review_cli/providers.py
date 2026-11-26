"""Model-tier mapping for the CLI.

The skill never hard-codes a provider model. A caller maps the portable tiers
``fast``, ``standard`` and ``strong`` to the models its provider exposes. No
network adapter ships in v0.1; the in-session skill uses the host's selector.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TIERS = ("fast", "standard", "strong")

DEFAULTS = {
    "fast": "fast",
    "standard": "standard",
    "strong": "strong",
}


@dataclass
class ModelTierMap:
    mapping: dict[str, str] = field(default_factory=lambda: dict(DEFAULTS))

    @classmethod
    def parse(cls, value: str | None) -> "ModelTierMap":
        mapping = dict(DEFAULTS)
        if not value:
            return cls(mapping)
        for part in value.split(","):
            if not part.strip():
                continue
            key, _, model = part.partition("=")
            key = key.strip()
            if key not in TIERS:
                raise ValueError(f"unknown model tier {key!r}; expected one of {', '.join(TIERS)}")
            if not model.strip():
                raise ValueError(f"model tier {key!r} has no model")
            mapping[key] = model.strip()
        return cls(mapping)

    def resolve(self, reviewer: str) -> str:
        if reviewer in {"convention", "docs"}:
            return self.mapping["fast"]
        if reviewer in {"correctness", "error_concurrency"}:
            return self.mapping["strong"]
        return self.mapping["standard"]
