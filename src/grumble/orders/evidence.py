"""Is a value's quote really in the order? The rule that sends a value to review (#62).

PDF text is untidy (line breaks mid-word, odd spacing, curly quotes), so a quote and a page are
compared on letters and digits only. A quote may run onto the next page.
"""

import re

from grumble.orders.schema import LIST_FIELDS, VALUE_FIELDS, Evidence, OrderRecord


def squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def quote_found(pages: list[str], evidence: Evidence) -> bool:
    """True when the quote is on its page (or runs from it onto the next)."""
    i = evidence.page - 1
    if not 0 <= i < len(pages) or not squash(evidence.quote):
        return False
    return squash(evidence.quote) in squash("".join(pages[i : i + 2]))


def unsupported(record: OrderRecord, pages: list[str]) -> list[str]:
    """Every value whose quote is not in the order, as 'field: value'. These go to review."""
    missing = []
    for name in LIST_FIELDS:
        for found in getattr(record, name):
            if not quote_found(pages, found):
                missing.append(f"{name}: {found.value}")
    for name in VALUE_FIELDS:
        found = getattr(record, name)
        if found is not None and not quote_found(pages, found):
            missing.append(f"{name}: {found.value}")
    return missing
