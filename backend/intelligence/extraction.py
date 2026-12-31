"""High-precision local patterns for fact candidates with page-level provenance."""

import re
from collections import defaultdict

from backend.intelligence.evidence import sections

MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE = re.compile(
    rf"\b(?:\d{{4}}-\d{{1,2}}-\d{{1,2}}|\d{{1,2}}[/.]\d{{1,2}}[/.]\d{{2,4}}|"
    rf"\d{{1,2}}(?:st|nd|rd|th)?\s+{MONTH}\s+\d{{4}}|{MONTH}\s+(?:\d{{1,2}},?\s+)?\d{{4}}|(?:19|20)\d{{2}})\b",
    re.I,
)
NUMBER = re.compile(
    r"(?<![\w.])(?:[$£€]\s*)?[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s?(?:%|"
    r"percent(?:age points)?\b|million\b|billion\b|USD\b|dollars\b|euros\b|"
    r"kg\b|km\b|kWh\b|MW\b|hours?\b|days?\b|months?\b|years?\b|liters?\b|"
    r"met(?:ers?|res?)\b|tons?\b|units?\b))?",
    re.I,
)
DEFINITION = re.compile(
    r"^(?:[Aa]n? |[Tt]he )?([\w][\w ()/-]{1,70}?)\s+"
    r"(?:means|refers to|is defined as|denotes|is (?:a|an) )\s*(.+)",
    re.I,
)
PROPER = re.compile(
    r"\b(?:[A-Z][\w'-]*[a-z][\w'-]*)(?:\s+(?:of\s+|and\s+)?[A-Z][\w'-]*){1,5}\b|\b[A-Z]{2,10}\b"
)
ORG = re.compile(
    r"\b(?:University|Institute|College|Inc|Corp|Council|Foundation|Laboratory|Agency|Ltd|Group|Company|Research|Department|Authority|Bank|Labs|Association|Ministry|Hospital|Center|Centre)\b"
)
PLACE = re.compile(
    r"\b(?:City|Valley|River|Harbor|Bay|Lake|Park|Station|Mountain|Observatory|Road|Street|County)\b"
)
PERSON_CUE = re.compile(
    r"(?:Dr\.?|Prof\.?|Mr\.?|Ms\.?|Mrs\.?|by|director|author|manager|engineer|researcher|officer|lead|coordinator|investigator|scientist|biologist|led by|contact)[: ]+$",
    re.I,
)


def entities(text):
    for match in PROPER.finditer(text):
        value = match[0].removeprefix("The ")
        if (
            not value
            or value in {"Dr", "Ms", "Mr"}
            or DATE.fullmatch(value)
            or re.fullmatch(MONTH, value, re.I)
        ):
            continue
        after = text[match.end() :]
        before = text[: match.start()]
        if ORG.search(value):
            label = "organization"
        elif value.startswith(("Project ", "Program ", "Programme ")):
            label = "project"
        elif PLACE.search(value):
            label = "location"
        elif value.isupper():
            label = "acronym"
        elif PERSON_CUE.search(before) or re.match(
            r"\s+(?:led|directed|managed|founded|reported|joined|wrote|oversaw|conducted|chairs|leads)\b",
            after,
        ):
            label = "person"
        elif re.search(r"\b(?:in|at|from|near)\s+$", before):
            label = "location"
        else:
            label = "proper_name"
        yield value, label
    for match in re.finditer(r"\b(?:in|at|near|from)\s+([A-Z][a-z]{2,})\b(?!\s+[A-Z])", text):
        if not re.fullmatch(MONTH, match[1], re.I):
            yield match[1], "location"


def extract(store, uid, limit):
    records = defaultdict(list)
    seen = set()

    def add(group, value, source, **extra):
        key = (group, value.casefold(), extra.get("meaning"))
        if key in seen:
            return
        seen.add(key)
        if len(records[group]) < limit:
            records[group].append({"value": value, "source": source, **extra})

    for section in sections(store, uid):
        for source in section.facts:
            text = source.text
            dates = list(DATE.finditer(text))
            for match in dates:
                add("dates", match[0], source)
            for match in NUMBER.finditer(text):
                if not any(d.start() <= match.start() < d.end() for d in dates):
                    add("statistics", match[0], source)
            if found := DEFINITION.search(text):
                add("definitions", found[1], source, meaning=found[2])
            for value, label in entities(text):
                add("entities", value, source, kind=label)
                if label in {"person", "proper_name"}:
                    add("names", value, source, kind=label)
    groups = ["dates", "statistics", "names", "entities", "definitions"]
    return {
        "document_id": uid,
        **{key: records[key] for key in groups},
        "counts": {key: sum(g == key for g, _, _ in seen) for key in groups},
        "limit_per_type": limit,
    }
