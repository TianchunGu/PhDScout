"""G5 - abstract retention / title-text layer and deterministic topic baseline.

Three layers are kept apart (issue #6):

- **source snapshot (raw)** - not this tool's business; lives in ignored
  `raw/` and is recorded by Evidence, never copied into canonical Evidence;
- **runtime text manifest (NON-CANONICAL)** - produced here;
- **tracked derived analysis** - topic counts, coverage, missingness; the tool
  does not push full-corpus abstract text into canonical Evidence.

V1 baseline is deterministic and embedding-free: whitespace/punctuation
tokenization plus frequency and prevalence counts. There is no vector DB, no
RAG, no semantic model, and no automatic mapping of tokens onto Advisor
`research_topics` unless an explicit vocabulary is supplied - unmatched
documents stay `OTHER`.
"""

from __future__ import annotations

import re
from collections import Counter

STOPWORDS = frozenset("""
a an the and or of for to in on at by with from as is are was were be been
using use used via toward towards new novel our we this that these those it
its their his her they them then than into over under between across based
can may must not no non all any both each more most other some such only own
same so too very s t don now will would should could high low large small
system systems approach approaches method methods study analysis results
""".split())

TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9+#\-]*")

TITLE_ONLY = "TITLE_ONLY"
ABSTRACT_TEXT = "TITLE_AND_ABSTRACT"


def tokens(text: str, *, min_len: int = 3) -> list[str]:
    """Deterministic lowercase token extraction (no stemming, no model)."""
    out: list[str] = []
    for raw in TOKEN_RE.findall(str(text)):
        tok = raw.lower().strip("-")
        if len(tok) < min_len:
            continue
        if tok.isdigit():
            continue
        if tok in STOPWORDS:
            continue
        out.append(tok)
    return out


def analyze(papers, *, min_len: int = 3, top_k: int = 30,
            vocabulary: dict[str, list[str]] | None = None) -> dict:
    """Title/abstract text layer with explicit coverage accounting."""
    documents: list[dict] = []
    token_counts: Counter[str] = Counter()
    by_year: dict[int, Counter[str]] = {}
    abstract_available = 0
    text_unresolved = 0

    for paper in papers:
        abstract = getattr(paper, "abstract", "") or ""
        if abstract.strip():
            abstract_available += 1
            scope = ABSTRACT_TEXT
            text = f"{paper.title} {abstract}"
        else:
            scope = TITLE_ONLY
            text = paper.title
        toks = tokens(text, min_len=min_len)
        if not toks:
            text_unresolved += 1
        token_counts.update(toks)
        if paper.year is not None:
            by_year.setdefault(paper.year, Counter()).update(toks)
        documents.append({
            "source_key": paper.source_key,
            "year": paper.year,
            "text_scope": scope,
            "token_count": len(toks),
            "tokens": sorted(set(toks)),
        })

    paper_count = len(papers)
    topic_state = "NOT_APPLIED"
    topic_papers: dict[str, list[str]] = {}
    if vocabulary:
        topic_state = "APPLIED__CONTROLLED_VOCABULARY"
        for key in sorted(vocabulary):
            topic_papers[key] = []
        for doc in documents:
            for key in sorted(vocabulary):
                kws = {k.lower() for k in vocabulary[key]}
                if kws & set(doc["tokens"]):
                    topic_papers[key].append(doc["source_key"])
        topic_papers["OTHER"] = [
            d["source_key"] for d in documents
            if not any(d["source_key"] in v for k, v in topic_papers.items()
                       if k != "OTHER")
        ]

    return {
        "topic_mapping": topic_state,
        "topic_papers": {k: sorted(v) for k, v in sorted(topic_papers.items())},
        "token_top": token_counts.most_common(top_k),
        "token_total_distinct": len(token_counts),
        "by_year_top": {
            str(y): c.most_common(10) for y, c in sorted(by_year.items())
        },
        "documents": documents,
        "coverage": {
            "paper_count": paper_count,
            "abstract_available_count": abstract_available,
            "abstract_coverage_rate": (round(abstract_available / paper_count, 6)
                                       if paper_count else 0.0),
            "title_only_count": paper_count - abstract_available,
            "text_unresolved_count": text_unresolved,
        },
        "layer_state": "RUNTIME_TEXT_MANIFEST__NON_CANONICAL",
        "embeddings": False,
        "vector_db": False,
        "semantic_backend": "NOT_ENABLED",
    }
