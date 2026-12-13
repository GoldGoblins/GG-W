"""Bounded editorial questions on exact paragraph spans; no model or effects.

YES means a declared lexical/length rule matched, never that prose is wrong.
Suggestions preserve uncertainty words; the author reviews every proposed edit.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import re

SCHEMA = "gg.research-prose.v1"
ENGINE_VERSION = "1"
MAX_TEXT = 131072
MAX_PARAGRAPHS = 256
MAX_PARAGRAPH = 8192
MAX_MARKS = 32
PROFILES = {
    "CONCISE_SV": {"title": "Kort sakprosa", "sentence_words": 24, "paragraph_words": 90},
    "TECHNICAL_SV": {"title": "Teknisk förklaring", "sentence_words": 40, "paragraph_words": 160},
}
_WORDS = re.compile(r"[^\W_]+(?:[-’'][^\W_]+)*", re.UNICODE)
_BREAK = re.compile(r"\r?\n[\t \r]*\r?\n+")
_SENTENCES = re.compile(r"[^.!?\n]+(?:[.!?]+|$)")
_RULES = (
    ("hedges", "Finns ord ur profilens lista för reservationer?", r"\b(?:kanske|möjligen|eventuellt|förmodligen|perhaps|possibly|arguably)\b", "Pröva om reservationen behövs. Behåll den när underlaget är osäkert."),
    ("intensifiers", "Finns ord ur listan för förstärkningar?", r"\b(?:väldigt|otroligt|extremt|oerhört|verkligen|very|extremely|incredibly)\b", "Pröva att ta bort förstärkningen; kontrollera betydelsen."),
    ("stock_opening", "Finns en listad metainledning?", r"\b(?:det är (?:viktigt|värt) att (?:notera|påpeka)|it is (?:important|worth noting) that)\b[,:]?\s*", "Pröva att börja med själva sakuppgiften."),
    ("stock_conclusion", "Finns en listad sammanfattningsfras?", r"\b(?:sammanfattningsvis|avslutningsvis|in summary|in short|to conclude)\b[,:]?", "Kontrollera om avslutet tillför något utöver föregående text."),
    ("vague_words", "Finns ord ur listan för vaga hänvisningar?", r"\b(?:saker|ting|diverse|aspekter|things|stuff|various)\b", "Ersätt med det konkreta föremålet om sammanhanget kräver det."),
    ("adjacent_repeat", "Upprepas samma ord direkt efter sig självt?", r"\b([^\W_]+)\s+\1\b", "Kontrollera om upprepningen är avsiktlig."),
    ("passive_words", "Finns någon av profilens listade passivformer?", r"\b(?:används|hanteras|genomförs|utförs|behandlas|beskrivs|is used|is handled|is performed)\b", "Ange den som gör arbetet när det hjälper läsaren. Detta är en ordlista, ingen grammatisk analys."),
)
_COMPILED = [(key, title, re.compile(pattern, re.I), advice) for key, title, pattern, advice in _RULES]


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _text(value, maximum, *, empty=True):
    if not isinstance(value, str) or len(value) > maximum or "\0" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
        raise ValueError("PROSE_TEXT_INVALID")
    if not empty and not value.strip():
        raise ValueError("PROSE_TEXT_REQUIRED")
    return value


def _paragraphs(text):
    spans, start = [], 0
    for stop in [*(m.span() for m in _BREAK.finditer(text)), (len(text), len(text))]:
        a, b = start, stop[0]
        while a < b and text[a].isspace():
            a += 1
        while b > a and text[b-1].isspace():
            b -= 1
        if a < b:
            if b-a > MAX_PARAGRAPH:
                raise ValueError("PROSE_PARAGRAPH_LIMIT")
            spans.append((a, b))
            if len(spans) > MAX_PARAGRAPHS:
                raise ValueError("PROSE_PARAGRAPH_LIMIT")
        start = stop[1]
    return spans


def analyze(text, profile="CONCISE_SV"):
    text = _text(text, MAX_TEXT)
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("PROSE_PROFILE_INVALID")
    config = PROFILES[profile]
    spans = _paragraphs(text)
    sentences = [[(a+m.start(), a+m.end(), " ".join(_WORDS.findall(m.group().casefold())))
                  for m in _SENTENCES.finditer(text[a:b]) if _WORDS.search(m.group())] for a, b in spans]
    counts = Counter(s[2] for group in sentences for s in group)
    revision = hashlib.sha256(_json([SCHEMA, ENGINE_VERSION, profile, config, _RULES, text]).encode("utf-8")).hexdigest()
    rows = []
    for index, (a, b) in enumerate(spans):
        body = text[a:b]
        questions = []

        def question(key, title, matches, advice):
            marks = [{"start": x, "end": y, "text": text[x:y]} for x, y in matches]
            questions.append(dict(id=key, question=title, answer="YES" if marks else "NO", count=len(marks),
                                  marks=marks[:MAX_MARKS], marks_truncated=len(marks) > MAX_MARKS, advice=advice))

        for key, title, regex, advice in _COMPILED:
            question(key, title, [(a+m.start(), a+m.end()) for m in regex.finditer(body)], advice)
        question("long_sentence", f"Har någon avgränsad mening fler än {config['sentence_words']} ord?",
                 [(x,y) for x,y,_ in sentences[index] if len(_WORDS.findall(text[x:y])) > config["sentence_words"]],
                 "Pröva en meningsdelning vid en faktisk tankegång. Punkttecken används som enkel gräns; förkortningar kan påverka resultatet.")
        word_count = len(_WORDS.findall(body))
        question("long_paragraph", f"Har stycket fler än {config['paragraph_words']} ord?", [(a,b)] if word_count > config["paragraph_words"] else [],
                 "Pröva ett nytt stycke där ämnet ändras; längd är ett redaktionellt val.")
        question("duplicate_sentence", "Återkommer samma ordsekvens som en annan avgränsad mening?",
                 [(x,y) for x,y,normalized in sentences[index] if counts[normalized] > 1],
                 "Jämför originalen innan du stryker en upprepning; siffror och betydelse måste kontrolleras av författaren.")
        # Never remove hedges or rewrite a factual assertion automatically.
        proposed = _COMPILED[1][2].sub("", body)
        proposed = _COMPILED[2][2].sub("", proposed)
        proposed = re.sub(r"[\t ]{2,}", " ", proposed).strip()
        if proposed:
            proposed = proposed[0].upper() + proposed[1:]
        else:
            proposed = body
        rows.append(dict(id=f"p{index+1}:{a}", index=index+1, start=a, end=b, original=body, proposal=proposed,
                         proposal_kind="EDITORIAL_DRAFT", words=word_count, questions=questions,
                         matched_questions=sum(q["answer"] == "YES" for q in questions)))
    return dict(schema=SCHEMA, status="PROSE_READY" if rows else "PROSE_EMPTY", engine_version=ENGINE_VERSION,
                revision=revision, profile=profile, profile_definition=dict(config), original=text, paragraphs=rows,
                profiles=[dict(id=k, **v) for k,v in PROFILES.items()], model_calls=0, action_authority="NONE",
                scope="Heuristiska ordlistor och längdgränser för svenska/engelska. YES är en regelträff, inte en verifierad bugg eller objektiv stilpoäng. Förslag måste granskas; originalet ändras aldrig.")


def review(text, profile, expected_revision, edits):
    result = analyze(text, profile)
    if expected_revision != result["revision"]:
        return dict(status="STALE", reason="PROSE_REVISION_CHANGED", action_authority="NONE")
    if not isinstance(edits, list) or len(edits) > len(result["paragraphs"]):
        raise ValueError("PROSE_EDITS_INVALID")
    rows = {r["id"]: r for r in result["paragraphs"]}
    seen = set()
    for edit in edits:
        if not isinstance(edit, dict) or set(edit) != {"id", "proposal", "comment", "decision"}:
            raise ValueError("PROSE_EDIT_INVALID")
        key = edit["id"]
        if not isinstance(key, str) or key not in rows or key in seen or edit["decision"] not in ("DRAFT", "ACCEPTED", "REJECTED"):
            raise ValueError("PROSE_EDIT_INVALID")
        seen.add(key)
        rows[key].update(proposal=_text(edit["proposal"], MAX_PARAGRAPH), comment=_text(edit["comment"], 2048), decision=edit["decision"])
    for row in rows.values():
        row.setdefault("decision", "DRAFT")
        row.setdefault("comment", "")
    return dict(schema="gg.research-prose-review.v1", status="PROSE_REVIEW_READY", analysis=result,
                review_origin="DECLARED_EDITORIAL_DATA", originals_modified=False,
                model_calls=0, action_authority="NONE")
