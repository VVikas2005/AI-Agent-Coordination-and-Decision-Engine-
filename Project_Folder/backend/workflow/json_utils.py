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


def as_number(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        num = float(value)
        return num if math.isfinite(num) else None
    if isinstance(value, str):
        cleaned = value.replace(",", "").strip()
        match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
        if match:
            try:
                num = float(match.group(0))
                return num if math.isfinite(num) else None
            except ValueError:
                return None
    return None
