#!/usr/bin/env python3
"""facts_report.py — what an upstream sync would change in Frey's facts table (T-0116, AD132 ⑤).

    python3 frey/facts_report.py <old.json> <new.json> [--schema frey/facts-1.schema.json] [--threshold 0.3]
                                 [--verdict <file>]

Both files are facts tables as frey/models_facts.py writes them (the fork's `dev` before the sync, and
after merging upstream). Prints a Markdown report for the pull request: the new table checked against the
schema (when jsonschema is installed; a table that does not fit makes the exit code 1), then — for Frey's
presets only — the prices that moved by more than the threshold (30 % by default) either way, the models
models.dev removed, and the new ones.

T-0251 ⑤: the sync merges into `dev` by itself unless something needs a person ([`blocking`]); `--verdict`
writes those reasons, one per line (an empty file: merge), for .github/workflows/frey-sync.yml.
Standard library only (jsonschema optional).
"""

import json
import sys

PRICES = ("input", "output", "reasoning", "cache_read", "cache_write")

# T-0251 ⑤: what stops the sync from merging by itself. Calibrated on the four weeks 11-23 → 12-18 (every one
# of them had dozens of prices moving by more than 30 %, models removed and limits going down — real changes,
# mostly OpenRouter's and Qwen's — so those are listed, not blocking; none of the four weeks trips these):
# - a first-party input or output price that moves by JUMP times or more either way (a unit or decimal slip;
#   the four weeks: 0; OpenRouter's, copied from its own API by upstream's bot, moved 3x or more for 2-6
#   models a week, so the aggregators are left out);
# - a preset with MIN_PRESET models or more losing PRESET_GONE of them, or the table losing TABLE_GONE: a
#   provider gone wholesale, not deprecations (the table check from MIN_TABLE models up; ours has ~1,250) (one week: at most 27 % of mistral's 41 and 7.2 % of the
#   table; the four weeks at once, as a sync that missed weeks sees them: 36 % of qwen's 112, 13.7 %).
AGGREGATORS = frozenset({"openrouter"})
JUMP = 3.0
MIN_PRESET = 10
MIN_TABLE = 100
PRESET_GONE = 0.5
TABLE_GONE = 0.2


def flag(argv, name, default):
    return argv[argv.index(name) + 1] if name in argv else default


def models(table):
    out = {}
    for preset, p in table.get("providers", {}).items():
        for mid, m in p.get("models", {}).items():
            out[(preset, mid)] = m
    return out


def moved(old, new, threshold):
    """(preset, model, price, before, after, change) for each price that moved by more than `threshold`
    (a price that appeared or went away counts as moved)."""
    out = []
    for key in sorted(set(old) & set(new)):
        a, b = old[key].get("cost") or {}, new[key].get("cost") or {}
        for name in PRICES:
            x, y = a.get(name), b.get(name)
            if x == y:
                continue
            if x is None or y is None:
                out.append((*key, name, x, y, None))
                continue
            change = (y - x) / x if x else float("inf")
            if abs(change) > threshold:
                out.append((*key, name, x, y, change))
    return out


def blocking(old, new, errors):
    """T-0251 ⑤: why this sync needs a person (an empty list: it merges by itself). `old` and `new` as
    `models()` returns them; `errors` from `schema_errors` (None: not checked)."""
    out = []
    if errors:
        out.append(f"the new table does not fit the schema ({len(errors)} problem(s))")
    for key in sorted(set(old) & set(new)):
        if key[0] in AGGREGATORS:
            continue
        a, b = old[key].get("cost") or {}, new[key].get("cost") or {}
        for name in ("input", "output"):
            x, y = a.get(name), b.get(name)
            if x and y and (y / x >= JUMP or x / y >= JUMP):
                out.append(f"{key[0]} / {key[1]}: {name} price {x} -> {y} (x{y / x:.2f})")
    counts, gone = {}, {}
    for preset, _ in old:
        counts[preset] = counts.get(preset, 0) + 1
    for preset, _ in set(old) - set(new):
        gone[preset] = gone.get(preset, 0) + 1
    for preset in sorted(gone):
        if counts[preset] >= MIN_PRESET and gone[preset] / counts[preset] >= PRESET_GONE:
            out.append(f"{preset}: {gone[preset]} of its {counts[preset]} models removed")
    if len(old) >= MIN_TABLE and len(set(old) - set(new)) / len(old) >= TABLE_GONE:
        out.append(f"{len(set(old) - set(new))} of the table's {len(old)} models removed")
    return out


def schema_errors(table, schema_path):
    try:
        import jsonschema  # noqa: PLC0415 (optional)
    except ImportError:
        return None
    with open(schema_path, encoding="utf-8") as f:
        schema = json.load(f)
    validator = jsonschema.Draft202012Validator(schema)
    return [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in validator.iter_errors(table)][:20]


def report(old, new, threshold, errors):
    o, n = models(old), models(new)
    lines = ["## Frey's facts table after this sync", ""]
    reasons = blocking(o, n, errors)
    lines.append(f"- upstream `{old.get('upstream_commit', '?')[:12]}` → `{new.get('upstream_commit', '?')[:12]}`; "
                 f"{len(o)} → {len(n)} models of Frey's presets")
    if errors is None:
        lines.append("- schema: not checked (jsonschema is not installed)")
    elif errors:
        lines.append(f"- **schema: {len(errors)} problem(s) — do not merge as it is**")
        lines += [f"  - {e}" for e in errors]
    else:
        lines.append("- schema: fits `facts-1`")
    lines += ["", f"### Needs a person ({len(reasons)})", ""]
    lines += [f"- {r}" for r in reasons] or ["None (the table's part of it): frey-sync merges this into `dev` by itself "
                                             "when models.dev's own validation and the catalog's check pass too."]
    changes = moved(o, n, threshold)
    removed = sorted(set(o) - set(n))
    added = sorted(set(n) - set(o))
    lines += ["", f"### Prices that moved by more than {threshold:.0%} ({len(changes)})", ""]
    if changes:
        lines += ["| preset | model | price | before | after | change |", "|---|---|---|---|---|---|"]
        for preset, mid, name, x, y, change in changes:
            shown = "appeared" if x is None else "went away" if y is None else f"{change:+.0%}"
            lines.append(f"| {preset} | {mid} | {name} | {x} | {y} | {shown} |")
    else:
        lines.append("None.")
    lines += ["", f"### Models removed upstream ({len(removed)})", ""]
    lines += [f"- {p} / {m}" for p, m in removed] or ["None."]
    lines += ["", f"### New models ({len(added)})", ""]
    lines += [f"- {p} / {m} ({n[(p, m)].get('name', '')})" for p, m in added[:200]] or ["None."]
    if len(added) > 200:
        lines.append(f"- … and {len(added) - 200} more")
    lines += ["", "Corrections go into `frey/overrides/models-facts-overrides.toml`, never into upstream's files."]
    return "\n".join(lines) + "\n", reasons


def main(argv):
    if len(argv) < 3:
        sys.exit(__doc__)
    with open(argv[1], encoding="utf-8") as f:
        old = json.load(f)
    with open(argv[2], encoding="utf-8") as f:
        new = json.load(f)
    errors = schema_errors(new, flag(argv, "--schema", "frey/facts-1.schema.json"))
    text, reasons = report(old, new, float(flag(argv, "--threshold", "0.3")), errors)
    sys.stdout.write(text)
    verdict = flag(argv, "--verdict", None)
    if verdict:
        with open(verdict, "w", encoding="utf-8") as f:
            f.write("".join(f"{r}\n" for r in reasons))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
