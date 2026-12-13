"""Pure bounded lexical retrieval; original memory text and identity stay intact.

The caller owns source validation and current-state selection. This helper
never reads a store, interprets authority, or infers semantic equivalence.
"""
from __future__ import annotations

import math
import unicodedata

MATCHER_REVISION = "BOUNDED_UNICODE_LEXICAL_V1"
MATCHER = MATCHER_REVISION
UNCERTAINTY = "LEXICAL_MATCHING_NOT_SEMANTIC_RECALL"
MAX_CANDIDATES = 512
MAX_RETURN = 6
MAX_QUERY_CHARS = 240
MAX_TEXT_CHARS = 4096
MAX_QUERY_TERMS = 24
MAX_FEATURE_TERMS = 64
RELEVANCE_FLOOR_RATIO = .60
MMR_RELEVANCE_WEIGHT = .70
_STOP = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "your", "you",
    "are", "was", "have", "has", "not", "but", "jag", "det", "den", "att",
    "och", "för", "med", "som", "ett", "till", "vill", "när", "hur", "vad",
    "alla", "allt", "then", "than", "into", "over", "just", "also",
})
_GENERIC_SOURCES = frozenset({"", "unknown", "local:remember"})


def _fold(value):
    return "".join(char for char in unicodedata.normalize("NFKD", value)
                   if not unicodedata.category(char).startswith("M"))


def _terms(text):
    value = unicodedata.normalize("NFKC", text).casefold()
    found, current = [], []
    for char in value + " ":
        if unicodedata.category(char)[0] in {"L", "N", "M"} or char == "_":
            current.append(char)
        elif current:
            token = "".join(current)
            current.clear()
            # Combining marks cannot turn a two-letter query into a long stem.
            length = sum(unicodedata.category(c)[0] in {"L", "N"} for c in token)
            if length >= 3 and token not in _STOP:
                found.append(token)
    return list(dict.fromkeys(found))


def tokens(text, *, limit=MAX_FEATURE_TERMS, accent_fold=False):
    """Search tokens only; never use these to replace stored source text or IDs."""
    if not isinstance(text, str) or type(limit) is not int or not 0 <= limit <= MAX_FEATURE_TERMS:
        raise ValueError("MATCH_TOKENS_INVALID")
    result = _terms(text[:MAX_TEXT_CHARS])
    if accent_fold:
        result = list(dict.fromkeys(_fold(token) for token in result))
    return tuple(result[:limit])


def _features(row):
    result = _terms(row["statement"][:MAX_TEXT_CHARS])
    truncated = len(row["statement"]) > MAX_TEXT_CHARS or len(result) > MAX_FEATURE_TERMS
    result = result[:MAX_FEATURE_TERMS]
    extra = row.get("tokens", ())
    if isinstance(extra, (list, tuple)):
        truncated = truncated or len(extra) > MAX_FEATURE_TERMS
        for value in extra[:MAX_FEATURE_TERMS]:
            if isinstance(value, str):
                result.extend(tokens(value[:128]))
            if len(set(result)) >= MAX_FEATURE_TERMS:
                truncated = True
                break
    return tuple(dict.fromkeys(result))[:MAX_FEATURE_TERMS], truncated


def _partial(query, candidate):
    # Avoid broad two/three-letter substring matches and very short fragments.
    return (len(query) >= 4 and candidate.startswith(query) and len(query) * 2 >= len(candidate)
            or len(query) >= 5 and query in candidate and len(query) / len(candidate) >= .60)


def _match(wanted, features):
    exact, folded = set(features), {_fold(value) for value in features}
    matched, weights, modes = [], [], []
    for term in wanted:
        if term in exact:
            weight, mode = 1., "EXACT"
        elif _fold(term) in folded:
            weight, mode = .92, "ACCENT_FOLDED"
        elif any(_partial(_fold(term), candidate) for candidate in folded):
            weight, mode = .68, "PARTIAL"
        else:
            continue
        matched.append(term)
        weights.append(weight)
        modes.append(mode)
    mode = "PARTIAL" if "PARTIAL" in modes else "ACCENT_FOLDED" if "ACCENT_FOLDED" in modes else "EXACT"
    return sum(weights) / len(wanted) if wanted else 0., matched, mode


def _source_group(row):
    source = row.get("source_ref")
    source = source if isinstance(source, dict) else {}
    identity = row.get("source_id", source.get("source_id", ""))
    scope = row.get("source_scope", source.get("scope", "UNKNOWN"))
    identity = identity.strip() if isinstance(identity, str) else ""
    if (identity.casefold() in _GENERIC_SOURCES
            or identity.casefold().startswith(("memory:", "local:remember:"))):
        return None
    return scope.strip()[:256] if isinstance(scope, str) else "UNKNOWN", identity[:512]


def _similarity(first, second):
    def jaccard(name):
        union = first[name] | second[name]
        return len(first[name] & second[name]) / len(union) if union else 0.
    # Different indexing/query terms must not disguise the same retained text
    # as diverse evidence. Both the display passage and search features count.
    overlap = max(jaccard("features"), jaccard("statement_features"))
    same_source = first["source_group"] is not None and first["source_group"] == second["source_group"]
    return max(overlap, .25 if same_source else 0.)


def _metrics(rows):
    pairs = [_similarity(first, second) for i, first in enumerate(rows) for second in rows[i+1:]]
    return {
        "unique_source_groups": len({row["source_group"] for row in rows if row["source_group"] is not None}),
        "unknown_source_groups": sum(row["source_group"] is None for row in rows),
        "mean_pair_similarity": round(sum(pairs) / len(pairs), 6) if pairs else 0.,
        "mean_lexical_score": round(sum(row["lexical"] for row in rows) / len(rows), 6) if rows else 0.,
    }


def select(query, candidates, *, limit=MAX_RETURN):
    """Rank a current-state candidate snapshot, including legacy token records.

    Pass all active candidates from the bounded shared index, not just exact
    posting hits. Source validation, supersession and STATE? remain the caller's
    responsibility. Even an empty result retains the lexical uncertainty note.
    EXACT means normalized-token equality after NFKC/casefold, not byte equality.
    """
    if (not isinstance(query, str) or not isinstance(candidates, (list, tuple))
            or type(limit) is not int or not 0 <= limit <= MAX_RETURN):
        raise ValueError("MATCH_REQUEST_INVALID")
    all_terms = _terms(query[:MAX_QUERY_CHARS])
    wanted = tuple(all_terms[:MAX_QUERY_TERMS])
    metadata = {
        "matcher": MATCHER, "candidate_count": min(len(candidates), MAX_CANDIDATES),
        "candidate_total": len(candidates), "eligible_count": 0, "returned": 0,
        "truncated": len(candidates) > MAX_CANDIDATES or len(query) > MAX_QUERY_CHARS or len(all_terms) > MAX_QUERY_TERMS,
        "diversification": "RELEVANCE_GUARDED_MMR", "uncertainty": UNCERTAINTY,
        "relevance_floor": 0., "query_terms": len(wanted), "duplicate_ids_omitted": 0,
        "feature_truncated": False, "score_basis": "LEXICAL_COVERAGE_WITH_CAPPED_SUPPORT",
    }
    prepared, seen = [], set()
    for row in candidates[:MAX_CANDIDATES]:
        if (not isinstance(row, dict) or not isinstance(row.get("lesson_id"), str)
                or not row["lesson_id"] or not isinstance(row.get("statement"), str)):
            continue
        if row["lesson_id"] in seen:
            metadata["duplicate_ids_omitted"] += 1
            continue
        seen.add(row["lesson_id"])
        # Defensive exclusion only: the caller still selects valid current heads.
        if row.get("state_status") == "INACTIVE" or row.get("active") is False:
            continue
        features, clipped = _features(row)
        metadata["feature_truncated"] = metadata["feature_truncated"] or clipped
        lexical, matched, mode = _match(wanted, features)
        if lexical <= 0:
            continue
        support = row.get("support", 1)
        support = support if type(support) is int and support > 0 else 1
        boost = math.log1p(min(support, 16)) / math.log(17) * .08
        baseline = row.get("score", support * len(matched))
        if type(baseline) is int:
            baseline = float(min(max(baseline, 0), 1_000_000_000))
        elif type(baseline) is not float or not math.isfinite(baseline):
            baseline = 0.
        prepared.append({"row": row, "features": {_fold(term) for term in features},
            "statement_features": {_fold(term) for term in tokens(row["statement"])},
            "source_group": _source_group(row), "lexical": lexical, "matched": matched,
            "mode": mode, "relevance": lexical + boost, "baseline": baseline})
    floor = max((row["lexical"] for row in prepared), default=0.) * RELEVANCE_FLOOR_RATIO
    eligible = [row for row in prepared if row["lexical"] >= floor]
    metadata.update(eligible_count=len(eligible), relevance_floor=round(floor, 6))
    baseline = sorted(eligible, key=lambda row: (-row["baseline"], row["row"]["lesson_id"]))[:limit]
    selected, remaining = [], list(eligible)
    while remaining and len(selected) < limit:
        def rank(row):
            redundancy = max((_similarity(row, prior) for prior in selected), default=0.)
            utility = MMR_RELEVANCE_WEIGHT * row["relevance"] - (1-MMR_RELEVANCE_WEIGHT) * redundancy
            return -utility, -row["relevance"], -row["baseline"], row["row"]["lesson_id"]
        chosen = min(remaining, key=rank)
        remaining.remove(chosen)
        selected.append(chosen)
    hits = []
    for position, row in enumerate(selected, 1):
        hits.append(dict(row["row"], score=round(row["relevance"], 6),
            lexical_score=round(row["lexical"], 6), match_mode=row["mode"],
            matched_terms=list(row["matched"]), diversity_rank=position,
            matcher_revision=MATCHER_REVISION, diversification="RELEVANCE_GUARDED_MMR",
            match_uncertainty=UNCERTAINTY))
    metadata.update(_metrics(selected), returned=len(hits))
    metadata["truncated"] = metadata["truncated"] or metadata["feature_truncated"] or len(eligible) > len(hits)
    metadata.update({"baseline_" + name: value for name, value in _metrics(baseline).items()})
    return {"hits": hits, "metadata": metadata}
