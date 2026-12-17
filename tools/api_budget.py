#!/usr/bin/env python3
"""Application-level spending limit for the knowledge base's OpenAI usage.

This sits in addition to the hard budget set in the OpenAI project itself. The
budget (``api_budget_usd``) and per-model prices (``prices_usd_per_mtok``) are
in config/matching.json; the ledger is state/api-usage.csv (git-ignored).

* Before an indexing run or a query batch starts, :func:`allow` compares the
  estimated cost with what is left and refuses to START anything that would go
  over. Work already running is never interrupted.
* After an operation, :func:`record` writes the tokens and cost to the ledger.
  Where the provider's actual usage is not available the row is marked
  ``estimated``; the OpenAI usage dashboard is the authority for actual spend.

Claude's own usage (writing the CVs) is separate and is not counted here.

Usage:
  python3 tools/api_budget.py --status
  python3 tools/api_budget.py --gate index [--input kb/graphrag/input]   # exit 3 if over budget
  python3 tools/api_budget.py --gate query --tokens 12000
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import matching

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.environ.get("API_USAGE_CSV", os.path.join(ROOT, "state", "api-usage.csv"))
FIELDS = ["time", "operation", "model", "input_tokens", "output_tokens", "cost_usd", "estimated", "note"]
# GraphRAG reads each chunk several times (entity extraction with gleanings,
# summaries, community reports): completion tokens processed per input token.
INDEX_PASSES = 15
INDEX_OUTPUT_RATIO = 0.25


class BudgetExceeded(RuntimeError):
    pass


def _cfg():
    return matching.load()


def budget():
    """The configured budget in USD (None = no application-level limit)."""
    b = _cfg().get("api_budget_usd")
    return None if b is None else float(b)


def price(model):
    """(input, output) USD per million tokens for a model."""
    table = {k: v for k, v in (_cfg().get("prices_usd_per_mtok") or {}).items() if not k.startswith("_")}
    if model not in table:
        raise KeyError(f"no price for model {model!r} in config/matching.json prices_usd_per_mtok")
    p = table[model]
    return float(p.get("input", 0)), float(p.get("output", 0))


def count_tokens(text, model="gpt-4o-mini"):
    """Token count with tiktoken (installed with GraphRAG); ~4 chars/token otherwise."""
    try:
        import tiktoken
        try:
            enc = tiktoken.encoding_for_model(model)
        except KeyError:
            enc = tiktoken.get_encoding("o200k_base")
        return len(enc.encode(text or ""))
    except Exception:
        return max(1, len(text or "") // 4)


def cost(model, input_tokens, output_tokens=0):
    pin, pout = price(model)
    return (input_tokens * pin + output_tokens * pout) / 1_000_000


def spent():
    if not os.path.isfile(LEDGER):
        return 0.0
    with open(LEDGER, newline="", encoding="utf-8") as fh:
        return sum(float(r.get("cost_usd") or 0) for r in csv.DictReader(fh))


def remaining():
    b = budget()
    return None if b is None else b - spent()


def allow(operation, estimated_cost):
    """Raise BudgetExceeded if starting this operation would exceed the budget."""
    left = remaining()
    if left is not None and estimated_cost > left:
        raise BudgetExceeded(
            f"{operation}: estimated ${estimated_cost:.2f} exceeds the remaining budget "
            f"${left:.2f} (of ${budget():.2f}; spent ${spent():.2f}). Not started. Raise "
            "api_budget_usd in config/matching.json if the candidate approves.")
    return True


def record(operation, model, input_tokens, output_tokens=0, estimated=True, note=""):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    new = not os.path.isfile(LEDGER)
    with open(LEDGER, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"time": dt.datetime.now().isoformat(timespec="seconds"), "operation": operation,
                    "model": model, "input_tokens": int(input_tokens), "output_tokens": int(output_tokens),
                    "cost_usd": f"{cost(model, input_tokens, output_tokens):.6f}",
                    "estimated": "yes" if estimated else "no", "note": note})


def estimate_index(input_dir, chat_model, embed_model):
    """(tokens in corpus, estimated cost) of a full GraphRAG index build."""
    text = ""
    for p in glob.glob(os.path.join(input_dir, "**", "*"), recursive=True):
        if os.path.isfile(p) and p.endswith((".txt", ".md", ".csv", ".json")):
            text += open(p, encoding="utf-8", errors="ignore").read() + "\n"
    tok = count_tokens(text, chat_model)
    chat_in = tok * INDEX_PASSES
    chat_out = int(chat_in * INDEX_OUTPUT_RATIO)
    est = cost(chat_model, chat_in, chat_out) + cost(embed_model, tok * 2)
    return tok, est, chat_in, chat_out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--gate", choices=["index", "query"])
    ap.add_argument("--input", default=os.path.join(ROOT, "kb", "graphrag", "input"))
    ap.add_argument("--tokens", type=int, default=0, help="query: input tokens of the batch")
    ap.add_argument("--chat-model", default=os.environ.get("GRAPHRAG_CHAT_MODEL", "gpt-4o-mini"))
    ap.add_argument("--embed-model", default=os.environ.get("GRAPHRAG_EMBED_MODEL", "text-embedding-3-small"))
    ap.add_argument("--record", action="store_true", help="with --gate: also log the estimate as spent")
    args = ap.parse_args()
    try:
        b = budget()
    except matching.ConfigError as exc:
        print(f"budget: configuration error: {exc}")
        return 2
    if args.status or not args.gate:
        print(f"budget ${b:.2f}" if b is not None else "budget: no application-level limit set")
        print(f"spent  ${spent():.4f} (ledger {os.path.relpath(LEDGER, ROOT)})")
        if b is not None:
            print(f"left   ${remaining():.4f}")
        return 0
    try:
        if args.gate == "index":
            tok, est, cin, cout = estimate_index(args.input, args.chat_model, args.embed_model)
            print(f"index estimate: corpus {tok:,} tokens -> ~{cin:,} in / {cout:,} out with "
                  f"{args.chat_model} + embeddings ~= ${est:.2f}")
            in_tok, out_tok = cin, cout
        else:
            est = cost(args.chat_model, args.tokens, args.tokens // 4)
            print(f"query estimate: {args.tokens:,} tokens ~= ${est:.4f}")
            in_tok, out_tok = args.tokens, args.tokens // 4
        allow(args.gate, est)
    except BudgetExceeded as exc:
        print(f"BUDGET STOP: {exc}")
        return 3
    except KeyError as exc:
        print(f"BUDGET STOP: {exc}")
        return 3
    if args.record:
        record(args.gate, args.chat_model, in_tok, out_tok, estimated=True, note="pre-run estimate")
    print("BUDGET OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
