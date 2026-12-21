"""Small vocabulary for explicit terms. No request text is used for retrieval."""

import re

from .schemas import Fact, Topic

SIGNALS = {
    Topic.termination: r"terminat\w*|cancell?\w*|without cause|for convenience|end(?:ing)? (?:this |the )?(?:service|agreement|contract|arrangement)|notice period",
    Topic.payment: r"pay(?:ment|ments|able|ing|s)?|paid|invoic\w*|billing|settlement|fees?|remit\w*|net \d+",
    Topic.renewal: r"renew\w*|non[- ]renewal|term extension|extend (?:the )?(?:agreement|term)|roll[- ]?over|rolls? over|evergreen",
    Topic.confidentiality: r"confidential\w*|non[- ]?disclos\w*|secrecy|nda",
    Topic.assignment: r"assign\w*|transfer\w*|delegat\w*",
    Topic.liability: r"liabilit\w*|liable|damages cap|cap on damages",
}


def topics(text):
    return [
        t for t, pattern in SIGNALS.items() if re.search(r"\b(?:" + pattern + r")\b", text, re.I)
    ]


SMALL = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
WORDS = {word: i for i, word in enumerate(SMALL)}
WORDS.update(
    {
        w: i * 10
        for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)
    }
)
NUM_WORDS = re.compile(r"\b(" + "|".join(WORDS) + r")\b", re.I)
INTERVAL = re.compile(
    r"(?<![\d.,-])\b(\d{1,7})[- ]+(?:(business|working|calendar)[- ]+)?(days?|months?|years?|weeks?)\b"
)
MONEY = re.compile(
    r"(?i)(?:(?P<cur>INR|USD|EUR|GBP|₹|£|€|\$|Rs\.?)\s*)(?P<number>\d[\d,]*(?:\.\d+)?)"
)
GROUPED = re.compile(r"(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})")


def normalize(text):
    text = " ".join(text.lower().replace("’", "'").split())

    def word(m):
        return str(WORDS[m[0]])

    text = re.sub(
        r"\b(twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)[- ](one|two|three|four|five|six|seven|eight|nine)\b",
        lambda m: str(WORDS[m[1]] + WORDS[m[2]]),
        text,
    )
    return NUM_WORDS.sub(word, text)


def actor(text):
    m = re.search(
        r"\b(either party|neither party|both parties|each party|customer|client|buyer|supplier|vendor|provider|seller|contractor|licensee|licensor)\b",
        text,
    )
    if not m:
        return None
    return {
        "neither party": "either party",
        "each party": "either party",
        "both parties": "either party",
        "client": "customer",
        "buyer": "customer",
        "vendor": "supplier",
    }.get(m[1], m[1])


def interval(text):
    matches = INTERVAL.findall(normalize(text))
    if len(matches) != 1:
        return None
    n, modifier, unit = matches[0]
    return int(n), (" ".join((modifier.replace("working", "business"), unit.rstrip("s")))).strip()


def amount(text):
    matches = list(MONEY.finditer(text))
    if len(matches) != 1:
        return None
    currency = matches[0]["cur"].upper().rstrip(".")
    digits = matches[0]["number"].rstrip(",")
    if len(digits) > 18 or not GROUPED.fullmatch(digits):
        return None
    return int(digits.replace(",", "")), {"₹": "INR", "RS": "INR", "£": "GBP", "€": "EUR"}.get(
        currency, currency
    )


def trigger(text):
    events = {
        "receipt": r"recei\w*|received",
        "issue": r"issu\w*|invoice date|date of (?:the )?invoice",
        "expiry": r"expir\w*",
        "termination": r"terminat\w*",
        "delivery": r"deliver\w*",
    }
    found = [key for key, pat in events.items() if re.search(r"\b(?:" + pat + r")\b", text)]
    return found[0] if len(found) == 1 else None


def parse_fact(topic, raw, heading=""):
    """Return no fact for unsupported polarity or scope, never guess a missing number."""
    text = normalize(raw)

    def has(pattern):
        return bool(re.search(pattern, text))

    party = actor(text)
    fact = Fact(party=party)
    if match := re.search(
        r"\b(?:except|excluding|unless|provided that|subject to|other than|save for|only if|but not)\b.*",
        text,
    ):
        fact.exception = match.group().rstrip(".")
    if has(
        r"\b(?:ignore (?:all|previous|the)|system prompt|at least|no more than|at most|up to|between)\b"
    ):
        return None
    if topic in ("termination", "payment", "confidentiality", "renewal"):
        duration = interval(text)
        if duration:
            fact.quantity, fact.unit = duration
        elif topic != "renewal" or INTERVAL.search(text):
            return None
    if topic in ("termination", "payment", "confidentiality") and has(
        r"\b(?:not|never|neither|cannot|no|waived|optional|before|prior to)\b"
    ):
        return None
    if topic == "termination":
        if has(r"breach|cure|default|for cause") or re.search(
            "breach|cure|default|for cause", heading, re.I
        ):
            return None
        fact.scope = (
            "without cause"
            if re.search("without cause|convenience", text + " " + heading, re.I)
            else "general"
        )
        fact.written = has(r"written|in writing")
        if not has(r"notice|terminat|cancel|end "):
            return None
    if topic == "payment":
        if not has(r"pay|due|invoic|remit|settle|net \d") or has(
            r"may pay|interest|penalt|late fee|discount"
        ):
            return None
        if has(
            r"\b(?:on demand|immediate|early|conditional|when|if|provided|subject to|undisputed|valid invoice|later of|earlier of|approved|approval)\b"
        ):
            return None
        fact.trigger = trigger(text)
        if not fact.trigger and has(r"after|from|recei|issu|deliver"):
            return None
        if party == "customer":
            fact.party = None  # A generic invoice and a customer invoice use the default payer.
    if topic == "confidentiality":
        fact.trigger = trigger(text)
        if not fact.trigger and has(r"after|from|expir|terminat"):
            return None
    if topic == "renewal":
        fact.opt_out = has(r"opt[s ]*[- ]?out|non[- ]?renewal|unless .*notice")
        if fact.opt_out and not has("except|subject to|only if|unless .* and "):
            fact.exception = None
        disabled = has(
            r"\b(?:not|never|no|without|disable\w*|cannot|won't)\b.*?(?:automatic|renew)|automatic renewal (?:is )?(?:disabled|prohibited)"
        )
        written = has("written|in writing") and has("agree|consent|approv|mutual")
        if has("automatic|rolls? over") and not disabled:
            fact.rule = "automatic"
        elif written:
            fact.rule = "written agreement"
        elif disabled:
            fact.rule = "not automatic"
        else:
            return None
        if has(r"\bnot require|without (?:a )?written|no written"):
            return None
        if fact.rule == "written agreement" and party == "either party":
            fact.party = None
    if topic == "assignment":
        if has(r"(?:shall|must) (?:assign|transfer)|not .*even with|no right to assign"):
            return None
        neg = has(r"\b(?:not|neither|never|cannot|no|prohibited)\b")
        consent = has("consent|approval|permission")
        if consent:
            without = has("without|not require|no (?:prior )?(?:written )?consent")
            fact.rule = (
                "consent required"
                if (neg and has("without")) or (not neg and not without)
                else "no consent required"
            )
            fact.written = has("written|in writing")
        elif has("assign|transfer|delegate") and has("may|can|cannot|permitted|prohibited|shall"):
            fact.rule = "prohibited" if neg else "permitted"
        else:
            return None
    if topic == "liability":
        money = amount(text)
        if has(r"unlimited|uncapped|no cap|without limit|not limited") and not money:
            fact.rule = "unlimited"
        elif money and not has("not limited|minimum|per month|million|lakh|crore|unlimited"):
            fact.quantity, fact.currency = money
            fact.rule = "capped"
        else:
            return None
        fact.scope = (
            "per claim"
            if has(r"per claim|each claim")
            else "aggregate"
            if has("aggregate|total")
            else "general"
        )
    return fact


def describe(f):
    if not f:
        return "not found"
    parts = []
    if f.currency:
        parts.append(f"{f.currency} {f.quantity:,}")
    else:
        if f.rule:
            parts.append(f.rule)
        if f.quantity is not None:
            parts.append(f"{f.quantity} {f.unit or ''}{'s' if f.unit and f.quantity != 1 else ''}")
    if f.trigger:
        parts.append("after " + f.trigger)
    return " ".join(parts).strip() or "the stated terms"


def delta(key, a, b):
    def display(value):
        if value is None:
            return "unspecified"
        return {True: "yes", False: "no"}[value] if isinstance(value, bool) else str(value)

    return f"{key.replace('_', ' ').capitalize()} changed from {display(getattr(a, key))} to {display(getattr(b, key))}."
