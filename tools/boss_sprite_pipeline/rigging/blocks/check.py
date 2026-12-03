"""The shape every check has: numbers against declared limits, each blocking or only reporting."""
from __future__ import annotations

import operator
from typing import NamedTuple

OPS = {"==": operator.eq, "<=": operator.le, ">=": operator.ge, "<": operator.lt, ">": operator.gt}


class Check(NamedTuple):
    """One number with a limit; blocks, or only reports."""
    metric: str
    op: str
    value: float
    blocks: bool

    def passes(self, number) -> bool:
        return number is not None and bool(OPS[self.op](number, self.value))


def evaluate(checks: dict, measured: dict) -> dict:
    """checks: {check: [Check...]}; measured: {check: numbers}. A check passes when its blocking rules do."""
    out = {}
    for name, rules in checks.items():
        nums = measured.get(name)
        if nums is None:
            out[name] = {"pass": False, "gate": any(r[3] for r in rules), "error": "not measured"}
            continue
        results = []
        for metric, op, value, gate in rules:
            got = nums.get(metric)
            ok = Check(metric, op, value, gate).passes(got)
            results.append({"metric": metric, "got": got, "rule": f"{op} {value}", "pass": ok, "gate": gate})
        gate_rules = [r for r in results if r["gate"]]
        out[name] = {"pass": all(r["pass"] for r in gate_rules) if gate_rules else True,
                     "gate": bool(gate_rules), "rules": results, "numbers": nums}
    return out
