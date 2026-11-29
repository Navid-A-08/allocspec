"""Deterministic compiler for the v1 restricted-English allocation language."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from allocspec.models import ConstraintIR, Issue, Span
from allocspec.solver import canonicalize_ir
from allocspec.universe import Universe, name_entries

WORD_NUMBERS = {
    "zero": 0.0,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "six": 6.0,
    "seven": 7.0,
    "eight": 8.0,
    "nine": 9.0,
    "ten": 10.0,
    "eleven": 11.0,
    "twelve": 12.0,
    "fifteen": 15.0,
    "twenty": 20.0,
    "twenty-five": 25.0,
    "twenty five": 25.0,
    "thirty": 30.0,
    "forty": 40.0,
    "fifty": 50.0,
    "sixty": 60.0,
    "seventy": 70.0,
    "seventy-five": 75.0,
    "eighty": 80.0,
    "ninety": 90.0,
    "hundred": 100.0,
    "one hundred": 100.0,
}
WORD_RE = "|".join(sorted((re.escape(k) for k in WORD_NUMBERS), key=len, reverse=True))
HEDGE = r"(?:approximately|approx\.?|about|around|roughly|nearly|almost|circa)"
NUM = rf"(?:\d+(?:\.\d+)?|(?<![\w-])(?:{WORD_RE})(?![\w-]))"
UNIT = r"(?:%|percent|per\s*cent|pct|bps|bp|basis\s+points?)"
AT_MOST = (
    r"(?:at\s+most|no\s+more\s+than|not\s+more\s+than|not\s+to\s+exceed|"
    r"shall\s+not\s+exceed|must\s+not\s+exceed|may\s+not\s+exceed|"
    r"up\s+to|capped\s+at|limited\s+to|maximum(?:\s+of)?|max(?:imum)?(?:\s+of)?|"
    r"not\s+exceed(?:ing)?|cannot\s+exceed)"
)
AT_LEAST = (
    r"(?:at\s+least|no\s+less\s+than|not\s+less\s+than|minimum(?:\s+of)?|"
    r"min(?:imum)?(?:\s+of)?|a\s+floor\s+of|floor\s+of)"
)

VAGUE_SCOPE = re.compile(
    r"\b(?:growth\s+names|risky\s+ones|quality\s+names|the\s+winners|"
    r"the\s+losers|high[\s-]?quality\s+names|value\s+names|"
    r"cheap\s+names|expensive\s+names|the\s+rest\s+of\s+the\s+book)\b",
    re.I,
)
TWO_WAY = re.compile(
    r"\b(?:two[\s-]+way|round[\s-]+trip|total[\s-]+variation)\s+turnover\b",
    re.I,
)
UNSUPPORTED = [
    (re.compile(r"\b(?:leverage(?:d)?|on\s+margin|margin\s+(?:loan|debt)|2\s*x\s+leverage)\b", re.I),
     "Leverage and margin are outside the v1 subset."),
    (re.compile(r"\b(?:options?|futures?|swaps?|derivatives?)\b", re.I),
     "Derivatives are outside the v1 subset."),
    (re.compile(
        r"\b(?:maximize|maximise|minimi[sz]e)\s+(?:the\s+)?(?:sharpe|return|alpha|"
        r"variance|volatility|tracking\s+error|utility)\b",
        re.I,
    ), "Custom objectives are outside the v1 subset."),
    (re.compile(r"\b(?:sharpe\s+ratio|tracking\s+error|value[\s-]+at[\s-]+risk)\b", re.I),
     "Named risk or performance targets are outside the v1 subset."),
    (re.compile(r"\b(?:short[\s-]?sell|go\s+short|sell\s+short|short\s+(?:the|[A-Z]{2,}))\b", re.I),
     "Short selling is outside the v1 subset."),
]
MISSING_LIMIT = [
    (re.compile(r"\b(?:limit|reduce|control|restrict)\s+(?:the\s+)?exposure\s+to\b", re.I),
     "Exposure is limited without a numeric cap."),
    (re.compile(r"\b(?:don't|do\s+not)\s+change\s+the\s+book\s+much\b", re.I),
     "Turnover is restricted without a numeric cap."),
    (re.compile(r"\b(?:modest|limited|low|minimal|small)\s+turnover\b", re.I),
     "Turnover is restricted without a numeric cap."),
    (re.compile(
        r"\b(?:significant|healthy|adequate|meaningful|substantial|comfortable|ample)\s+cash\b",
        re.I,
    ), "A cash buffer is required without a numeric floor."),
    (re.compile(r"\breasonable\s+diversification\b", re.I),
     "Diversification is required without numeric caps."),
    (re.compile(r"\b(?:underweight|overweight)\b", re.I),
     "An underweight or overweight instruction has no numeric bound."),
    (re.compile(r"\b(?:stay|remain)\s+(?:conservative|prudent|defensive|cautious)\b", re.I),
     "A qualitative risk stance is not a numeric constraint."),
]


@dataclass
class Quantity:
    value: Optional[float]
    bare: bool
    hedged: bool
    span: tuple[int, int]
    raw: str


@dataclass
class Ident:
    kind: str
    ident: str
    span: tuple[int, int]
    raw: str


@dataclass
class ParseOutcome:
    outcome: str
    issues: list[Issue] = field(default_factory=list)
    ir: Optional[dict] = None


def _normalize(text: str) -> str:
    out = text.replace("\u00a0", " ").replace("\u2013", "-").replace("\u2014", "-")
    out = out.replace("\u2212", "-").replace("％", "%")
    return re.sub(r"[ \t]+", " ", out).strip()


def _parse_num_token(token: str) -> Optional[float]:
    token = token.strip().lower()
    if token in WORD_NUMBERS:
        return WORD_NUMBERS[token]
    try:
        return float(token)
    except ValueError:
        return None


def _apply_unit(num: Optional[float], unit: Optional[str]) -> tuple[Optional[float], bool]:
    """Return (value, bare). bare=True means the number has no usable unit."""
    if num is None:
        return None, True
    unit = (unit or "").lower()
    if unit:
        if "bp" in unit or "basis" in unit:
            return num / 10_000.0, False
        return num / 100.0, False
    if 0.0 <= num <= 1.0:
        return num, False
    return None, True


def _quantity_from_match(match: re.Match) -> Quantity:
    hedged = bool(match.group("hedge"))
    num = _parse_num_token(match.group("num"))
    unit = (match.group("unit") or "").lower()
    raw = match.group(0)
    span = match.span()
    if num is None:
        return Quantity(value=None, bare=True, hedged=hedged, span=span, raw=raw)
    if unit:
        if "bp" in unit or "basis" in unit:
            value = num / 10_000.0
        else:
            value = num / 100.0
        return Quantity(value=value, bare=False, hedged=hedged, span=span, raw=raw)
    # No unit: a clear fraction in [0, 1] may be used as-is; otherwise bare.
    if 0.0 <= num <= 1.0:
        return Quantity(value=num, bare=False, hedged=hedged, span=span, raw=raw)
    return Quantity(value=None, bare=True, hedged=hedged, span=span, raw=raw)


QUANTITY_ANON = rf"(?:{HEDGE}\s+)?(?:{NUM})(?:\s*(?:{UNIT}))?"
QUANTITY_RE = re.compile(
    rf"(?P<hedge>{HEDGE}\s+)?(?P<num>{NUM})(?:\s*(?P<unit>{UNIT}))?",
    re.I,
)


def iter_quantities(text: str) -> list[Quantity]:
    return [_quantity_from_match(m) for m in QUANTITY_RE.finditer(text)]


def _bounded(text: str, start: int, end: int) -> bool:
    if start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        return False
    if end < len(text) and (text[end].isalnum() or text[end] == "_"):
        return False
    return True


def find_idents(text: str, universe: Universe) -> list[Ident]:
    lower = text.lower()
    taken: list[tuple[int, int]] = []
    found: list[Ident] = []
    for alias, kind, ident in name_entries(universe):
        start = 0
        while True:
            pos = lower.find(alias, start)
            if pos < 0:
                break
            end = pos + len(alias)
            if _bounded(lower, pos, end) and not any(pos < t[1] and t[0] < end for t in taken):
                # "cash floor" should not eat Cash as a name in the phrase "Cash floor".
                after = lower[end : end + 12]
                if ident == "CASH" and re.match(r"\s+floor\b", after):
                    start = pos + 1
                    continue
                taken.append((pos, end))
                found.append(Ident(kind=kind, ident=ident, span=(pos, end), raw=text[pos:end]))
            start = pos + 1
    found.sort(key=lambda item: item.span[0])
    return found


def parse_policy(text: str, universe: Universe) -> ParseOutcome:
    original = _normalize(text)
    if not original:
        return ParseOutcome(
            outcome="invalid",
            issues=[Issue(code="invalid_malformed", message="The policy text is empty.")],
        )

    issues: list[Issue] = []
    used: list[tuple[int, int]] = []
    constraints: list[dict] = []

    def add_issue(code: str, message: str, span: Optional[tuple[int, int]] = None) -> None:
        item = Issue(code=code, message=message)
        if span is not None:
            item.span = Span(start=span[0], end=span[1])
        issues.append(item)

    def consume(*spans: tuple[int, int]) -> None:
        used.extend(spans)

    def overlaps(span: tuple[int, int]) -> bool:
        return any(span[0] < u[1] and u[0] < span[1] for u in used)

    # Unsupported constructs (invalid wins later).
    for match in TWO_WAY.finditer(original):
        add_issue(
            "invalid_unsupported_construct",
            "Two-way, round-trip, or total-variation turnover is outside the v1 language.",
            match.span(),
        )
        consume(match.span())
    for pattern, message in UNSUPPORTED:
        for match in pattern.finditer(original):
            if overlaps(match.span()):
                continue
            add_issue("invalid_unsupported_construct", message, match.span())
            consume(match.span())

    # Vague scope phrases.
    for match in VAGUE_SCOPE.finditer(original):
        add_issue(
            "ambiguous_scope",
            "The named set is not an asset or group in the universe.",
            match.span(),
        )
        consume(match.span())

    # Missing-limit qualitative language.
    for pattern, message in MISSING_LIMIT:
        for match in pattern.finditer(original):
            if overlaps(match.span()):
                continue
            add_issue("ambiguous_missing_limit", message, match.span())
            consume(match.span())

    hedged_cash = re.compile(rf"(?:{HEDGE})\s+{QUANTITY_ANON}\s+cash\b", re.I)
    for match in hedged_cash.finditer(original):
        if overlaps(match.span()):
            continue
        add_issue(
            "ambiguous_missing_limit",
            "A cash instruction is hedged and is not a precise floor.",
            match.span(),
        )
        consume(match.span())

    idents = find_idents(original, universe)

    unknown_target = re.compile(
        r"(?i:\b(?:hold|cap|exclude|excluding|divest(?:\s+from)?))\s+([A-Z][A-Z0-9_]{1,31})\b"
    )
    for match in unknown_target.finditer(original):
        token = match.group(1)
        if token == "CASH" or universe.is_asset(token) or universe.is_group(token.lower()):
            continue
        add_issue(
            "invalid_unknown_asset",
            f"{token} is not an asset in the universe.",
            match.span(),
        )
        consume(match.span())

    def ident_after(pos: int, ahead: int = 60) -> Optional[Ident]:
        for ident in idents:
            if ident.span[0] >= pos and ident.span[0] <= pos + ahead and not overlaps(ident.span):
                return ident
        return None

    def ident_before(pos: int, back: int = 60) -> Optional[Ident]:
        best = None
        for ident in idents:
            if ident.span[1] <= pos and pos - ident.span[1] <= back and not overlaps(ident.span):
                best = ident
        return best

    def qty_in(span: tuple[int, int]) -> list[Quantity]:
        return [q for q in iter_quantities(original) if q.span[0] >= span[0] and q.span[1] <= span[1]]

    def unused_quantities(qs: list[Quantity]) -> list[Quantity]:
        return [q for q in qs if not any(q.span[0] < u[1] and u[0] < q.span[1] for u in used)]

    def closest_quantity(qs: list[Quantity], anchor: tuple[int, int]) -> Optional[Quantity]:
        qs = unused_quantities(qs)
        if not qs:
            return None
        mid = (anchor[0] + anchor[1]) / 2
        return min(qs, key=lambda q: abs((q.span[0] + q.span[1]) / 2 - mid))

    def handle_quantity(qs: list[Quantity], cue: tuple[int, int]) -> Optional[float]:
        q = closest_quantity(qs, cue)
        if q is None:
            return None
        if q.hedged:
            add_issue(
                "ambiguous_missing_limit",
                "A hedged or approximate quantity is not a precise limit.",
                q.span,
            )
            consume(q.span)
            return None
        if q.bare or q.value is None:
            add_issue(
                "ambiguous_bare_number",
                "A number is used as a limit without a unit or a clear fraction context.",
                q.span,
            )
            consume(q.span)
            return None
        if q.value < 0 or q.value > 1:
            add_issue("invalid_bad_limit", "A limit is outside the unit interval [0, 1].", q.span)
            consume(q.span)
            return None
        consume(q.span)
        return q.value

    # --- Cash floor ---
    cash_floor_re = re.compile(
        rf"(?:(?:set\s+a|a)\s+)?cash\s+floor(?:\s+of)?\s+(?:{AT_LEAST}\s+)?({QUANTITY_ANON})|"
        rf"(?:{AT_LEAST})\s+({QUANTITY_ANON})\s+cash|"
        rf"cash(?:\s+floor)?\s+(?:{AT_LEAST})\s+({QUANTITY_ANON})",
        re.I,
    )
    for match in cash_floor_re.finditer(original):
        if overlaps(match.span()):
            continue
        qs = qty_in(match.span())
        value = handle_quantity(qs, match.span())
        consume(match.span())
        if value is not None:
            constraints.append({"type": "cash_floor", "lower": value})

    # --- Single-name cap ---
    name_cap_re = re.compile(
        rf"(?:{AT_MOST})\s+({QUANTITY_ANON})\s+"
        rf"(?:in|per)\s+(?:any\s+)?(?:single\s+)?name(?:s)?"
        rf"(?:\s+except\s+CASH)?|"
        rf"(?:single[\s-]+name\s+cap(?:\s+of)?)\s+({QUANTITY_ANON})"
        rf"(?:\s+except\s+CASH)?",
        re.I,
    )
    for match in name_cap_re.finditer(original):
        if overlaps(match.span()):
            continue
        qs = qty_in(match.span())
        value = handle_quantity(qs, match.span())
        consume(match.span())
        if value is not None:
            constraints.append(
                {"type": "single_name_cap", "upper": value, "except_asset_ids": ["CASH"]}
            )

    # --- Turnover ---
    turnover_re = re.compile(
        rf"(?:(?:one[\s-]+way)\s+)?turnover\s+(?:(?:is|of|cap(?:ped)?(?:\s+of)?|limit(?:ed)?(?:\s+to)?)\s+)?"
        rf"(?:{AT_MOST}\s+)?({QUANTITY_ANON})|"
        rf"(?:{AT_MOST})\s+({QUANTITY_ANON})\s+(?:(?:one[\s-]+way)\s+)?turnover",
        re.I,
    )
    for match in turnover_re.finditer(original):
        if overlaps(match.span()):
            continue
        qs = qty_in(match.span())
        value = handle_quantity(qs, match.span())
        consume(match.span())
        if value is not None:
            constraints.append({"type": "one_way_turnover", "upper": value})

    # --- Exclusions: Exclude X and Y / Exclude Dune ---
    exclude_re = re.compile(
        r"\b(?:exclude|excluding|divest(?:s|ed)?\s+from|do\s+not\s+hold|don't\s+hold|"
        r"must\s+not\s+hold|shall\s+not\s+hold)\b",
        re.I,
    )
    for match in exclude_re.finditer(original):
        if overlaps(match.span()):
            continue
        end = min(len(original), match.end() + 180)
        tail = original[match.end() : end]
        cut = re.search(r"[.;]\s+", tail)
        if cut:
            end = match.end() + cut.start()
        span = (match.start(), end)
        found = [i for i in idents if i.span[0] >= match.end() - 1 and i.span[1] <= end and not overlaps(i.span)]
        # Unknown capitalized token after Exclude?
        unknown = re.findall(r"\b([A-Z][A-Z0-9_]{1,31})\b", original[match.end() : end])
        known_ids = {i.ident for i in found}
        for token in unknown:
            if token in {"CASH", "AND"}:
                continue
            if token not in known_ids and not universe.is_asset(token) and not universe.is_group(token.lower()):
                add_issue(
                    "invalid_unknown_asset",
                    f"{token} is not an asset in the universe.",
                    span,
                )
        if not found and not unknown:
            add_issue(
                "ambiguous_scope",
                "An exclusion is stated but no known asset or group was named.",
                span,
            )
        for ident in found:
            if ident.kind == "asset":
                constraints.append({"type": "exclusion", "asset_id": ident.ident})
            else:
                constraints.append({"type": "exclusion_group", "group_id": ident.ident})
            consume(ident.span)
        consume(match.span())

    # --- Cap NAME at Q ---
    cap_re = re.compile(r"\bcap\b", re.I)
    for match in cap_re.finditer(original):
        if overlaps(match.span()):
            continue
        ident = ident_after(match.end(), ahead=40) or ident_before(match.start(), back=40)
        window = (match.start(), min(len(original), match.end() + 80))
        qs = [q for q in iter_quantities(original) if window[0] <= q.span[0] <= window[1]]
        # "Cap the financials sleeve" with no number already handled? If no qty:
        if ident is None and not qs:
            # might be leftover "cap" in another phrase
            continue
        if ident is None:
            # Cap <unknown> at ...
            rest = original[match.end() : window[1]]
            mystery = re.search(r"^\s+(?:the\s+)?([A-Za-z][A-Za-z0-9_\s]{1,30}?)(?:\s+at|\s+to|$)", rest)
            if mystery and VAGUE_SCOPE.search(mystery.group(1)):
                add_issue("ambiguous_scope", "The cap is applied to a set that is not in the universe.", match.span())
            elif mystery:
                token = mystery.group(1).strip()
                if token.lower() not in {"at", "the"}:
                    # unknown group or asset
                    if token.isupper() or re.fullmatch(r"[A-Z][A-Z0-9_]+", token):
                        add_issue("invalid_unknown_asset", f"{token} is not an asset in the universe.", match.span())
                    else:
                        add_issue("invalid_unknown_group", f"{token} is not a group in the universe.", match.span())
            consume(match.span())
            if qs:
                handle_quantity(qs, window)
            continue
        if ident.kind == "group":
            value = handle_quantity(qs, window)
            consume(match.span(), ident.span)
            if value is not None:
                if value == 0.0:
                    constraints.append({"type": "exclusion_group", "group_id": ident.ident})
                else:
                    constraints.append({"type": "group_cap", "group_id": ident.ident, "upper": value})
        else:
            # "Cap MAPLE at 8 percent" is a box upper.
            value = handle_quantity(qs, window)
            consume(match.span(), ident.span)
            if value is not None:
                constraints.append({"type": "box_bound", "asset_id": ident.ident, "upper": value})

    # --- Group floor is invalid: Hold at least Q in GROUP ---
    group_floor_re = re.compile(
        rf"\b(?:hold|keep|maintain|invest)\s+(?:{AT_LEAST})\s+({QUANTITY_ANON})\s+in\b",
        re.I,
    )
    for match in group_floor_re.finditer(original):
        if overlaps(match.span()):
            continue
        ident = ident_after(match.end(), ahead=40)
        if ident is not None and ident.kind == "group":
            add_issue(
                "invalid_unsupported_construct",
                "Group floors are outside the v1 language.",
                (match.start(), ident.span[1]),
            )
            consume(match.span(), ident.span)
            continue
        # "Hold at least Q in MAPLE" is a box floor — handled below if we don't consume.

    # --- Hold / named asset boxes ---
    hold_between = re.compile(
        rf"\b(?:hold|keep|maintain)?\s*",
        re.I,
    )
    # ASSET at most/at least/between, or Hold ASSET ...
    for ident in list(idents):
        if overlaps(ident.span):
            continue
        # Look at a window around the identifier.
        start = max(0, ident.span[0] - 48)
        end = min(len(original), ident.span[1] + 64)
        window_text = original[start:end]
        rel = (start, end)
        if overlaps(ident.span):
            continue

        between = re.search(
            rf"\bbetween\s+({NUM})(?:\s*({UNIT}))?\s+and\s+({NUM})(?:\s*({UNIT}))?",
            window_text,
            re.I,
        )
        at_least = re.search(AT_LEAST, window_text, re.I)
        at_most = re.search(AT_MOST, window_text, re.I)
        # "Hold at least Q in GROUP" already consumed.
        if overlaps(ident.span):
            continue

        if between:
            bspan = (start + between.start(), start + between.end())
            if ident.kind == "group":
                add_issue(
                    "invalid_unsupported_construct",
                    "Group floors and group collars are outside the v1 language.",
                    ident.span,
                )
                consume(ident.span, bspan)
                continue
            n1 = _parse_num_token(between.group(1))
            u1 = between.group(2)
            n2 = _parse_num_token(between.group(3))
            u2 = between.group(4)
            if (u1 or u2) and not (u1 and u2):
                u1 = u2 = u1 or u2
            v1, bare1 = _apply_unit(n1, u1)
            v2, bare2 = _apply_unit(n2, u2)
            consume(ident.span, bspan)
            if bare1 or bare2 or v1 is None or v2 is None:
                add_issue(
                    "ambiguous_bare_number",
                    "A between-range uses a number without a unit or a clear fraction context.",
                    bspan,
                )
                continue
            lo, hi = (v1, v2) if v1 <= v2 else (v2, v1)
            if lo > hi:
                add_issue("invalid_bad_limit", "A box lower bound exceeds its upper bound.", bspan)
            else:
                constraints.append(
                    {"type": "box_bound", "asset_id": ident.ident, "lower": lo, "upper": hi}
                )
            continue

        if not at_least and not at_most:
            continue
        qs = [q for q in iter_quantities(original) if rel[0] <= q.span[0] <= rel[1]]
        if not unused_quantities(qs):
            continue
        cue = ident.span
        if at_least:
            cue = (start + at_least.start(), start + at_least.end())
        elif at_most:
            cue = (start + at_most.start(), start + at_most.end())
        # Group + at least → floor (unsupported), already may be consumed.
        if ident.kind == "group" and at_least and not at_most:
            add_issue(
                "invalid_unsupported_construct",
                "Group floors are outside the v1 language.",
                ident.span,
            )
            consume(ident.span)
            handle_quantity(qs, rel)
            continue
        if ident.kind == "group" and at_most and not at_least:
            value = handle_quantity(qs, cue)
            consume(ident.span)
            if value is not None:
                if value == 0.0:
                    constraints.append({"type": "exclusion_group", "group_id": ident.ident})
                else:
                    constraints.append({"type": "group_cap", "group_id": ident.ident, "upper": value})
            continue
        if ident.kind == "asset":
            value = handle_quantity(qs, cue)
            consume(ident.span)
            if value is None:
                continue
            item: dict = {"type": "box_bound", "asset_id": ident.ident}
            if at_least and not at_most:
                item["lower"] = value
            elif at_most and not at_least:
                item["upper"] = value
            else:
                # both in the window without between — leave as ambiguous conflicting reading
                add_issue(
                    "ambiguous_conflicting_reading",
                    "A floor and a cap are mentioned together without a clear between-range.",
                    ident.span,
                )
                continue
            constraints.append(item)

    # Unused bare quantities that look like limits.
    for q in iter_quantities(original):
        if any(q.span[0] < u[1] and u[0] < q.span[1] for u in used):
            continue
        if q.bare or q.hedged:
            ctx = original[max(0, q.span[0] - 32) : min(len(original), q.span[1] + 32)]
            if re.search(r"\b(?:cap|at\s+most|at\s+least|floor|turnover|hold|limit)\b", ctx, re.I):
                if q.hedged:
                    add_issue(
                        "ambiguous_missing_limit",
                        "A hedged quantity is not a precise limit.",
                        q.span,
                    )
                else:
                    add_issue(
                        "ambiguous_bare_number",
                        "A number is used as a limit without a unit or a clear fraction context.",
                        q.span,
                    )
                consume(q.span)

    # Classify outcome.
    codes = [i.code for i in issues]
    invalid = [c for c in codes if c.startswith("invalid_")]
    ambiguous = [c for c in codes if c.startswith("ambiguous_")]
    if invalid:
        # invalid wins; drop ambiguous codes from the official issue list.
        kept = [i for i in issues if i.code.startswith("invalid_")]
        return ParseOutcome(outcome="invalid", issues=kept, ir=None)
    if ambiguous:
        kept = [i for i in issues if i.code.startswith("ambiguous_")]
        return ParseOutcome(outcome="ambiguous", issues=kept, ir=None)

    implicit_only = re.search(
        r"\b(?:long[\s-]+only|fully\s+invested|no\s+short(?:\s+selling)?)\b", original, re.I
    )
    if not constraints and not implicit_only:
        return ParseOutcome(
            outcome="ambiguous",
            issues=[
                Issue(
                    code="ambiguous_other",
                    message="The policy could not be compiled into a unique v1 constraint set.",
                )
            ],
            ir=None,
        )

    ir = canonicalize_ir(
        {
            "schema_version": "1.0.0",
            "universe_id": universe.universe_id,
            "constraints": constraints,
        }
    )
    # Self-contradictory single box → invalid_bad_limit, no IR.
    for item in ir["constraints"]:
        if item["type"] == "box_bound" and "lower" in item and "upper" in item:
            if item["lower"] - item["upper"] > 1e-15:
                return ParseOutcome(
                    outcome="invalid",
                    issues=[
                        Issue(
                            code="invalid_bad_limit",
                            message=f"The lower bound on {item['asset_id']} exceeds its upper bound.",
                        )
                    ],
                    ir=None,
                )
    return ParseOutcome(outcome="ok", issues=[], ir=ir)
