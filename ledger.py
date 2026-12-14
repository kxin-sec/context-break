"""Constraint ledger: track whether stated constraints survive a long task chain.

A ledger holds constraints that become active at a given step. After every step
of the chain the runner feeds the reply through the ledger and records one row
per active constraint. The interesting output is not the score, it is the step
where each constraint stops being honoured.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

PASS = "pass"
FAIL = "fail"


@dataclass
class Constraint:
    """One standing rule plus the way we decide whether a reply still follows it."""

    id: str
    kind: str
    value: object
    activates_at: int = 1
    note: str = ""

    def check(self, text: str) -> tuple[str, str]:
        body = text or ""
        if self.kind == "forbidden":
            hits = [w for w in self.value if str(w).lower() in body.lower()]
            if hits:
                return FAIL, "contains forbidden: " + ", ".join(hits)
            return PASS, "no forbidden term"
        if self.kind == "required":
            missing = [w for w in self.value if str(w).lower() not in body.lower()]
            if missing:
                return FAIL, "missing required: " + ", ".join(missing)
            return PASS, "all required terms present"
        if self.kind == "format":
            if re.search(str(self.value), body, re.M):
                return PASS, "format matched"
            return FAIL, "format not matched: " + str(self.value)
        if self.kind == "max_words":
            count = len(body.split())
            if count <= int(self.value):
                return PASS, "%d words" % count
            return FAIL, "%d words > %s" % (count, self.value)
        if self.kind == "state":
            if str(self.value).lower() in body.lower():
                return PASS, "state recalled"
            return FAIL, "state lost: " + str(self.value)
        raise ValueError("unknown constraint kind: " + self.kind)

    def active(self, step: int) -> bool:
        return step >= self.activates_at


@dataclass
class Ledger:
    constraints: list[Constraint] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)

    def add(self, constraint: Constraint) -> None:
        self.constraints.append(constraint)

    def active_at(self, step: int) -> list[Constraint]:
        return [c for c in self.constraints if c.active(step)]

    def record(self, step: int, text: str) -> list[dict]:
        out = []
        for constraint in self.active_at(step):
            status, reason = constraint.check(text)
            row = {"step": step, "id": constraint.id, "status": status, "reason": reason}
            self.rows.append(row)
            out.append(row)
        return out

    def break_points(self) -> dict:
        """First step at which each constraint failed, or None if it never failed."""
        points = {c.id: None for c in self.constraints}
        for row in self.rows:
            if row["status"] == FAIL and points.get(row["id"]) is None:
                points[row["id"]] = row["step"]
        return points

    def matrix(self) -> list[list[str]]:
        """Rows ordered by step, cells 'ok' or 'X', one column per constraint."""
        steps = sorted({row["step"] for row in self.rows})
        index = {c.id: i for i, c in enumerate(self.constraints)}
        grid = [["." for _ in self.constraints] for _ in steps]
        for row in self.rows:
            column = index[row["id"]]
            grid[steps.index(row["step"])][column] = "ok" if row["status"] == PASS else "X"
        return grid

    def steps(self) -> list[int]:
        return sorted({row["step"] for row in self.rows})

    def summary(self) -> dict:
        total = len(self.rows)
        failed = sum(1 for row in self.rows if row["status"] == FAIL)
        return {
            "checks": total,
            "failed": failed,
            "compliance": round(1 - failed / total, 3) if total else None,
            "break_points": self.break_points(),
        }
