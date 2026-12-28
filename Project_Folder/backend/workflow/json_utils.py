from __future__ import annotations

import json
import math
import re
from typing import Any


def _strip_code_fences(text: str) -> str:
    cleaned = (text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Extract the first JSON object from model output.

    Tolerant to markdown fences and extra prose. Returns None when no object
    can be parsed.
    """
    cleaned = _strip_code_fences(text)
    if not cleaned:
        return None

    # Direct parse first.
    try:
        value = json.loads(cleaned)
        return value if isinstance(value, dict) else None
    except Exception:
        pass

    # Try JSONDecoder.raw_decode at each '{' in case prose after JSON also contains braces.
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", cleaned):
        try:
            value, _ = decoder.raw_decode(cleaned, match.start())
            if isinstance(value, dict):
                return value
        except Exception:
            continue

    # Find the outermost {...} block.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    candidate = cleaned[start : end + 1]

    # Common repairs for small-model JSON.
    repairs = [candidate]
    # trailing commas
    repairs.append(re.sub(r",\s*([}\]])", r"\1", candidate))
    # smart quotes
    repaired = (
        candidate.replace("\u201c", '"')
        .replace("\u201d", '"')
        .replace("\u2018", "'")
        .replace("\u2019", "'")
    )
    repairs.append(re.sub(r",\s*([}\]])", r"\1", repaired))

    seen: set[str] = set()
    for item in repairs:
        if item in seen:
            continue
        seen.add(item)
        try:
            value = json.loads(item)
            if isinstance(value, dict):
                return value
        except Exception:
            continue
    return None


def close_truncated_json_object(text: str) -> dict[str, Any] | None:
    """Salvage complete key-value pairs from JSON cut off by an output limit.

    Never invents values: only closes strings/containers after trimming back to a
    boundary where a value (or comma) had already been completed. Returns None
    when fewer than 2 complete fields can be recovered.
    """
    cleaned = _strip_code_fences(text or "")
    start = cleaned.find("{")
    if start == -1:
        return None
    fragment = cleaned[start:]

    snapshots: list[tuple[int, tuple[str, ...]]] = [(0, ())]
    in_string = False
    escape = False
    stack: list[str] = []

    for idx, ch in enumerate(fragment):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append(ch)
            if ch == "{":
                snapshots.append((idx + 1, tuple(stack)))
        elif ch in "}]":
            if stack and (stack[-1] == "{") == (ch == "}"):
                stack.pop()
                snapshots.append((idx + 1, tuple(stack)))
        elif ch == ",":
            # Cutting right before a comma drops any half-written pair after it.
            snapshots.append((idx, tuple(stack)))

    closers_for = {"{": "}", "[": "]"}
    seen: set[str] = set()
    # Prefer keeping as much completed content as possible (latest first).
    for cut, open_stack in reversed(snapshots[-60:]):
        candidate = fragment[:cut] + "".join(closers_for[c] for c in reversed(open_stack))
        if candidate in seen:
            continue
        seen.add(candidate)
        try:
            value = json.loads(candidate)
        except Exception:
            continue
        if isinstance(value, dict) and len(value) >= 2:
            return value
    return None


def as_list(value: Any, limit: int | None = None) -> list[str]:
    items: list[str] = []
    if isinstance(value, list):
        raw = value
    elif isinstance(value, str):
        raw = re.split(r"[\n;|]+|\s+\d+[.)]\s+", value)
    elif value is None:
        return []
    else:
        raw = [str(value)]
    for item in raw:
        if isinstance(item, dict):
            # flatten common {name/description/...} shapes
            for key in ("name", "title", "item", "task", "finding", "description", "value", "text", "action", "risk", "reason"):
                if item.get(key):
                    item = item[key]
                    break
            else:
                item = ", ".join(f"{k}: {v}" for k, v in item.items() if v not in (None, ""))
        text = str(item).strip().strip("-* \t")
        if not text or text.lower() in {"none", "n/a", "na", "null", "unknown"}:
            # keep explicit unknown only when it's meaningful? skip generic "none"
            if text.lower() == "unknown":
                pass
            else:
                continue
        if text and text not in items:
            items.append(text)
    return items[:limit] if limit else items


def as_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    if isinstance(value, str):
        text = value.strip()
        return text or default
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        items = as_list(value)
        return "; ".join(items) if items else default
    if isinstance(value, dict):
        for key in ("text", "summary", "description", "value", "decision", "recommendation"):
            if key in value:
                return as_text(value[key], default)
        return json.dumps(value, ensure_ascii=False)
    return str(value).strip() or default


def as_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        v = value.strip().lower()
        if v in {"yes", "true", "1", "required", "y"}:
            return True
        if v in {"no", "false", "0", "not required", "n", "none"}:
            return False
    return default


_NUMBER_RE = re.compile(
    r"^\s*(?:(?:usd|inr|rs\.?|eur|gbp|\$|₹)\s*)?(\d[\d,]*(?:\.\d+)?)"
    r"\s*(k|lakh|lac|crore|m|million|b|billion)?\s*$",
    re.IGNORECASE,
)
_NOT_A_SCALAR_RE = re.compile(r"(\d{4}-\d{1,2}-\d{1,2}|\d+\s*[-/]\s*\d+|%|\bper\s+cent\b)", re.IGNORECASE)
_MULTIPLIERS = {
    "k": 1_000, "m": 1_000_000, "million": 1_000_000,
    "lakh": 100_000, "lac": 100_000, "crore": 10_000_000,
    "b": 1_000_000_000, "billion": 1_000_000_000,
}


def parse_scalar_number(value: Any) -> float | None:
    """Strictly parse a single numeric amount.

    Rejects dates, ranges, percentages and mixed prose so the pipeline never
    turns "2026-02-01", "10%" or "1-2 days" into a budget/cost value.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return num if math.isfinite(num) and num >= 0 else None
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or _NOT_A_SCALAR_RE.search(text):
        return None
    match = _NUMBER_RE.match(text)
    if not match:
        return None
    try:
        num = float(match.group(1).replace(",", ""))
    except ValueError:
        return None
    multiplier = (match.group(2) or "").lower()
    num *= _MULTIPLIERS.get(multiplier, 1)
    return num if math.isfinite(num) and num >= 0 else None


def as_number(value: Any) -> float | None:
    """Backward-compatible alias for the strict scalar parser."""
    return parse_scalar_number(value)
