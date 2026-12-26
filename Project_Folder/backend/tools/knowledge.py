"""SAMPLE knowledge base. Made-up notes for demonstration, not real policy."""

import re

_NOTES = (
    ("Supplier delay", "Confirm the new delivery date and identify a backup supplier."),
    ("Budget overrun", "Ask for approval before spending above the agreed budget."),
    ("Customer complaint", "Acknowledge the complaint and record the order ID."),
)
_IGNORED = frozenset({"the", "and", "for", "with", "our", "new"})


def search_knowledge_base(query: str) -> dict:
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        return {
            "success": False,
            "data": None,
            "error": "query must be 1 to 500 characters.",
        }
    wanted = _words(query)
    scored = [(len(wanted & _words(title + " " + text)), title, text) for title, text in _NOTES]
    matches = [
        {"title": title, "text": text, "sample": True}
        for score, title, text in sorted(scored, key=lambda item: -item[0])
        if score
    ]
    return {"success": True, "data": matches, "error": None}


def _words(value: str) -> set:
    return set(re.findall(r"[a-z]{3,}", value.lower())) - _IGNORED
