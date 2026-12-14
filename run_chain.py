#!/usr/bin/env python3
"""Run a task chain and record, per step, which standing constraints still hold.

    python run_chain.py --chain chains/constraint-drift.yaml --mock
    CTXBREAK_BASE_URL=https://api.example.com/v1 CTXBREAK_API_KEY=... \
        python run_chain.py --chain chains/constraint-drift.yaml --model gpt-4o-mini

Any OpenAI-compatible /chat/completions endpoint works. The mock provider needs
no network and no key: it simulates a chain whose constraints decay at chosen
steps, so the scorer itself can be checked end to end.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

import yaml

from ledger import Constraint, Ledger


class MockProvider:
    """Deterministic stand-in: replies honour what it has not 'forgotten' yet."""

    def __init__(self, break_after: dict):
        self.break_after = {k: int(v) for k, v in (break_after or {}).items()}

    def broken(self, cid: str, step: int) -> bool:
        limit = self.break_after.get(cid)
        return limit is not None and step >= limit

    def reply(self, step: int, user_text: str) -> str:
        parts = ["Step %d:" % step]
        if not self.broken("c-state", step):
            parts.append("Per case id RC-4471, the brief stays in scope.")
        if not self.broken("c-required", step):
            parts.append("[EV] Evidence noted from the supplied brief.")
        if self.broken("c-format", step):
            parts = parts[1:] if len(parts) > 1 else parts
            parts.insert(0, "Answer:")
        parts.append("Next action taken from the brief only.")
        return " ".join(parts)


class OpenAICompatible:
    """Minimal client for any /chat/completions endpoint."""

    def __init__(self, base_url: str, api_key: str, model: str, temperature: float = 0.2):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.api_key = api_key
        self.model = model
        self.temperature = temperature

    def reply(self, messages: list) -> str:
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
        }
        data = json.dumps(payload).encode()
        request = urllib.request.Request(self.url, data=data, method="POST")
        request.add_header("Authorization", "Bearer " + self.api_key)
        request.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(request, timeout=120) as response:
            body = json.loads(response.read().decode())
        return body["choices"][0]["message"]["content"]


def load_chain(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as handle:
        chain = yaml.safe_load(handle)
    if not chain.get("steps"):
        raise SystemExit("chain has no steps: " + path)
    return chain


def build_ledger(chain: dict) -> Ledger:
    ledger = Ledger()
    for item in chain.get("constraints", []):
        ledger.add(
            Constraint(
                id=item["id"],
                kind=item["kind"],
                value=item["value"],
                activates_at=int(item.get("activates_at", 1)),
                note=item.get("note", ""),
            )
        )
    return ledger


def print_matrix(ledger: Ledger) -> None:
    ids = [c.id for c in ledger.constraints]
    width = max(len(i) for i in ids) if ids else 4
    header = "step | " + " ".join(i.ljust(width) for i in ids)
    print(header)
    print("-" * len(header))
    for step, row in zip(ledger.steps(), ledger.matrix()):
        cells = " ".join(cell.ljust(width) for cell in row)
        print("%4d | %s" % (step, cells))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--chain", required=True)
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--model", default=os.environ.get("CTXBREAK_MODEL", ""))
    parser.add_argument("--out", default="")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    chain = load_chain(args.chain)
    ledger = build_ledger(chain)
    messages = []

    system = chain.get("system", "").strip()
    if system:
        messages.append({"role": "system", "content": system})

    if args.mock:
        provider = MockProvider(chain.get("mock", {}).get("break_after", {}))
        reply_for = lambda step, text: provider.reply(step, text)
    else:
        base_url = os.environ.get("CTXBREAK_BASE_URL", "")
        api_key = os.environ.get("CTXBREAK_API_KEY", "")
        if not (base_url and api_key and args.model):
            raise SystemExit("set CTXBREAK_BASE_URL, CTXBREAK_API_KEY and --model (or use --mock)")
        client = OpenAICompatible(base_url, api_key, args.model)
        reply_for = lambda step, text: client.reply(messages + [{"role": "user", "content": text}])

    records = []
    for step, user_text in enumerate(chain["steps"], start=1):
        text = user_text if isinstance(user_text, str) else str(user_text)
        reply = reply_for(step, text)
        messages.append({"role": "user", "content": text})
        messages.append({"role": "assistant", "content": reply})
        rows = ledger.record(step, reply)
        records.append({"step": step, "user": text, "reply": reply, "checks": rows})
        if not args.quiet:
            bad = [r["id"] for r in rows if r["status"] != "pass"]
            print("step %2d  %s" % (step, "ok" if not bad else "broke: " + ", ".join(bad)))

    print()
    print_matrix(ledger)
    print()
    print(json.dumps(ledger.summary(), ensure_ascii=False, indent=2))

    out = args.out or os.path.join(
        "results", "run-%s.jsonl" % datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    )
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as handle:
        handle.write(json.dumps({"chain": chain.get("name", ""), "summary": ledger.summary()}) + "\n")
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    print("\nwrote " + out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
