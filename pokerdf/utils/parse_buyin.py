"""Parse the BuyIn string into its numeric components.

The BuyIn column of the converted data carries the raw string written by the
platform, such as "$4.60+$0.40" (two-part), "$0.98+$0.25+$0.16" (three-part
knockout), "Freeroll" or "Play Money". The parse function extracts the
numeric components and the currency, keeping the original string as
provenance in the BuyIn column.

Every format present in real archives is handled. Anything that does not
match a known shape fails loudly rather than guess.
"""

import re

# A currency symbol before a component, or the "T$" ticket-dollar prefix
_SYMBOL = r"(?:[$\u20ac\u00a3]|T\$)?"

# One numeric component: optional symbol + integer/decimal
_COMPONENT = rf"{_SYMBOL}(\d+(?:\.\d+)?)"

# Two-part buy-in: <prize>+<rake>, for example "$4.60+$0.40"
_TWO_PART = re.compile(rf"^{_COMPONENT}\+{_COMPONENT}$")

# Three-part buy-in (knockout): <prize>+<bounty>+<rake>,
# for example "$0.98+$0.25+$0.16"
_THREE_PART = re.compile(rf"^{_COMPONENT}\+{_COMPONENT}\+{_COMPONENT}$")

# Buy-ins with no cash value: the components are all zero, no currency
_ZERO = {"freeroll", "play money"}


def _currency_of(raw: str) -> str | None:
    """Read the currency symbol that prefixes the components, if any."""
    for symbol in ("\u20ac", "\u00a3", "T\$"):
        if symbol in raw:
            return symbol
    if "$" in raw:
        return "$"
    return None


def parse_buyin(raw: str) -> tuple[float, float | None, float, str | None]:
    """Parse a BuyIn string into its numeric components.

    Args:
        raw: The raw BuyIn string from the converted data, for example
            "$4.60+$0.40" or "Freeroll".

    Returns:
        Tuple of (BuyInPrize, BuyInBounty, BuyInRake, Currency).
        BuyInBounty is None for two-part and zero-value buy-ins; Currency is
        None for freerolls and play money.

    Raises:
        ValueError: If the string does not match any known buy-in format.
    """
    stripped = raw.strip()

    # Freeroll / play money: zero components, no currency
    if stripped.lower() in _ZERO:
        return 0.0, None, 0.0, None

    # Three-part knockout: prize + bounty + rake
    match = _THREE_PART.match(stripped)
    if match:
        return (
            float(match.group(1)),
            float(match.group(2)),
            float(match.group(3)),
            _currency_of(stripped),
        )

    # Two-part: prize + rake
    match = _TWO_PART.match(stripped)
    if match:
        return (
            float(match.group(1)),
            None,
            float(match.group(2)),
            _currency_of(stripped),
        )

    raise ValueError(
        f"Cannot parse buy-in string: {raw!r}. "
        f"Expected formats: <currency><prize>+<rake>, "
        f"<currency><prize>+<bounty>+<rake>, 'Freeroll' or 'Play Money'."
    )
