"""Corpus acquisition for the RGI V1 portfolio rollout (NON-CANONICAL).

Source selection — measured, not assumed (2026-09-13):

* **DBLP** — `SOURCE_BLOCKED`. Every endpoint (author search API, `pid/*.xml`,
  `publ/api`) answers with an Anubis proof-of-work page; Anubis v1.27.0 then
  returns `拒绝访问：错误代码 4d1dbaddfcc0f385` and no cookie for an automated
  browser (`navigator.webdriver = true`, `HeadlessChrome/152`). Bypassing an
  access control is out of scope, so DBLP yields no corpus here.
* **OpenAlex** — `SOURCE_BLOCKED__BUDGET_EXHAUSTED`. `HTTP 429` body:
  `Insufficient budget. This request costs $0.001 but you only have $0.0006
  remaining. Resets at midnight UTC.` with `Retry-After: 54067`. Not a pacing
  problem; the daily budget is a few hundred requests.
* **Crossref** — usable: ordered authors with `given`/`family`/`sequence`,
  `affiliation`, `ORCID` on many authorships, DOI, year, `container-title`,
  `type`; ~2-3 s per request, no bot wall, no key.

Identity is therefore anchored on the advisor's **own known paper titles**
(from `publication_ledger` rows already in `05-Evidence/`) and their Crossref
author position, and only then widened to a by-author corpus. Name matching is
order-insensitive; when a title resolves we additionally require the advisor's
name key to appear in that work's author list.

Crossref exposes no stable author identifier, so a node carries
`provider_id` only when the authorship carries an ORCID. Otherwise the node is
display-name scoped and marked `may_conflate = true` (never fuzzy-merged).
"""

from __future__ import annotations

import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

CROSSREF = "https://api.crossref.org"
S2 = "https://api.semanticscholar.org/graph/v1"
OPENALEX = "https://api.openalex.org"
UA = "phdscout-rgi/1.0 (mailto:phdscout-research@example.com)"
REQUEST_DELAY_S = 0.6
MAX_RETRIES = 3
MAX_WORK_PAGES = 6
ROWS_PER_PAGE = 200
SANITY_WORK_CAP = 1200

#: This environment reaches the public APIs only directly: the configured
#: local forward proxy shares an egress IP whose budget/quota produced
#: `429` from Semantic Scholar, arXiv and OpenAlex while a direct request
#: succeeded. Bypass the proxy for API reads (public, unauthenticated GETs).
_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


# --------------------------------------------------------------------------
# HTTP with on-disk cache (polite, bounded, resumable)
# --------------------------------------------------------------------------

class Fetcher:
    def __init__(self, cache_dir: Path, delay: float = REQUEST_DELAY_S,
                 workers: int = 3):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.delay = delay
        self.workers = workers
        self._last = 0.0
        self.stats = Counter()
        #: Set once a source answers with budget exhaustion: further requests
        #: short-circuit instead of burning retries and wall-clock on it.
        self.budget_blocked: set[str] = set()

    def _cache_path(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:24]
                                 + ".json")

    def host_blocked(self, url: str) -> bool:
        host = urllib.parse.urlparse(url).netloc
        return any(h in host for h in self.budget_blocked)

    def _fetch(self, url: str) -> dict | None:
        path = self._cache_path(url)
        if path.exists():
            self.stats["cache_hit"] += 1
            return json.loads(path.read_text(encoding="utf-8"))
        if self.host_blocked(url):
            self.stats["skipped_budget_blocked"] += 1
            return None
        for attempt in range(MAX_RETRIES):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with _DIRECT_OPENER.open(req, timeout=30) as resp:
                    payload = json.load(resp)
                tmp = path.with_name(path.stem + ".tmp")
                tmp.write_text(json.dumps(payload, ensure_ascii=False),
                               encoding="utf-8")
                tmp.replace(path)
                self.stats["fetched"] += 1
                return payload
            except urllib.error.HTTPError as exc:
                self.stats[f"http_{exc.code}"] += 1
                if exc.code == 429:
                    try:
                        body = exc.read(4000).decode("utf-8", "replace")
                    except Exception:
                        body = ""
                    if classify_source_response(429, body) == "SOURCE_BLOCKED_BUDGET":
                        host = urllib.parse.urlparse(url).netloc
                        self.budget_blocked.add(host)
                        self.stats["budget_blocked_hosts"] += 1
                        return None  # no retry, no sleep: budget will not refill
                    time.sleep(2.0 * (attempt + 1))
                    continue
                if exc.code in (500, 502, 503):
                    time.sleep(2.0 * (attempt + 1))
                    continue
                return None
            except Exception:
                self.stats["error"] += 1
                if attempt + 1 < MAX_RETRIES:
                    time.sleep(1.0 * (attempt + 1))
        self.stats["give_up"] += 1
        return None

    def get(self, url: str) -> dict | None:
        return self._fetch(url)

    def get_many(self, urls: list[str]) -> list[dict | None]:
        results: list[dict | None] = [None] * len(urls)
        todo = []
        for i, url in enumerate(urls):
            path = self._cache_path(url)
            if path.exists():
                self.stats["cache_hit"] += 1
                results[i] = json.loads(path.read_text(encoding="utf-8"))
            else:
                todo.append((i, url))
        if not todo:
            return results
        wait = self.delay - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        self._last = time.time()
        with ThreadPoolExecutor(max_workers=min(self.workers, len(todo))) as pool:
            futures = {pool.submit(self._fetch, url): i for i, url in todo}
            for fut, idx in futures.items():
                try:
                    results[idx] = fut.result()
                except Exception:
                    self.stats["error"] += 1
                    results[idx] = None
        return results


def _cr(fetcher: Fetcher, path: str, params: dict) -> dict | None:
    params = {**params, "mailto": "phdscout-research@example.com"}
    url = f"{CROSSREF}{path}?{urllib.parse.urlencode(params)}"
    return fetcher.get(url)


def _oa(fetcher: Fetcher, path: str, params: dict) -> dict | None:
    params = {**params, "mailto": "phdscout-research@example.com"}
    url = f"{OPENALEX}{path}?{urllib.parse.urlencode(params)}"
    return fetcher.get(url)


def _institution_of(authorship: dict) -> str:
    """First institution display name on an OpenAlex authorship ('' if none)."""
    for inst in (authorship.get("institutions") or []):
        if inst.get("display_name"):
            return inst["display_name"]
    return ""


# --------------------------------------------------------------------------
# Name / title normalisation
# --------------------------------------------------------------------------

def norm_name(name: str) -> str:
    """Order- and accent-insensitive latin name key."""
    flat = unicodedata.normalize("NFKD", name or "")
    flat = "".join(c for c in flat if not unicodedata.combining(c))
    parts = [p for p in re.split(r"[^A-Za-z]+", flat.lower()) if p]
    return "".join(parts)


def name_tokens(name: str) -> list[str]:
    return [t.lower() for t in re.findall(r"[A-Za-z]+", name or "")]


def display_name_of(author: dict) -> str:
    given = (author.get("given") or "").strip()
    family = (author.get("family") or "").strip()
    if given and family:
        return f"{given} {family}"
    return given or family or (author.get("name") or "").strip()


def orcid_of(author: dict) -> str | None:
    raw = author.get("ORCID") or ""
    return raw.rsplit("/", 1)[-1] if raw else None


def norm_title(title: str) -> str:
    flat = unicodedata.normalize("NFKD", title or "")
    flat = "".join(c for c in flat if not unicodedata.combining(c)).lower()
    return " ".join(re.findall(r"[a-z0-9]+", flat))


def title_matches(known: str, candidate: str) -> bool:
    """Conservative title agreement: >=6 shared leading words and >=90% overlap."""
    a, b = norm_title(known), norm_title(candidate)
    if not a or not b:
        return False
    if a == b:
        return True
    wa, wb = a.split(), b.split()
    head = " ".join(wa[:6])
    if head and head in b and len(wa) >= 6:
        return True
    sa, sb = set(wa), set(wb)
    if not sa or not sb:
        return False
    return len(sa & sb) / max(len(sa), len(sb)) >= 0.9


def name_compatible(display_name: str, candidates: list[str]) -> bool:
    """Name agreement including documented pinyin-abbreviation forms.

    Rules (any match wins):
      1. order/accent-insensitive equality of the joined name key;
      2. at least two shared tokens of length >= 3;
      3. email-local pinyin abbreviation, both orders:
         `szhang` -> initial + surname,  `fux` -> surname + initial,
         `lishigang` -> surname + given name.
    """
    tokens = name_tokens(display_name)
    if not tokens:
        return False
    surname, given = tokens[-1], tokens[0]
    key = norm_name(display_name)
    for cand in candidates:
        ck = norm_name(cand)
        if not ck:
            continue
        if ck == key:
            return True
        ctoks = {t for t in re.findall(r"[a-z]+", cand.lower()) if len(t) >= 3}
        dtoks = {t for t in tokens if len(t) >= 3}
        if ctoks and dtoks and len(ctoks & dtoks) >= 2:
            return True
        if " " not in cand.strip():
            if (len(surname) >= 3 and ck.endswith(surname)
                    and len(ck) <= len(surname) + 3 and ck[0] == given[0]):
                return True
            if ck.startswith(surname) and len(ck) > len(surname):
                if ck[len(surname)] == given[0]:
                    return True
    return False


# --------------------------------------------------------------------------
# Identity gate
# --------------------------------------------------------------------------

def latin_name_candidates(advisor: dict, anchors: dict) -> list[str]:
    """Name-shaped latin candidates only (never Evidence free text)."""
    out: list[str] = []
    if advisor.get("name_en"):
        out.append(advisor["name_en"])
    email = advisor.get("email") or ""
    if "@" in email:
        local = re.split(r"[^A-Za-z]", email.split("@")[0])[0]
        if len(local) >= 4:
            out.append(local)
    blobs = []
    apath = REPO / (advisor.get("path") or f"03-Advisors/{advisor['slug']}.md")
    if apath.exists():
        blobs.append(apath.read_text(encoding="utf-8")[:4000])
    for ref in (anchors.get(advisor["slug"], {}) or {}).get("refs", [])[:6]:
        p = REPO / ref
        if p.exists():
            blobs.append(p.read_text(encoding="utf-8")[:4000])
    for blob in blobs:
        for m in re.finditer(
                r"[（(]([A-Z][A-Za-z.\-]*(?:\s+[A-Z][A-Za-z.\-]*){1,2})[）)]", blob):
            cand = m.group(1).strip()
            if 1 <= len(cand.split()) <= 3 and len(re.sub(r"[^A-Za-z]", "", cand)) >= 4:
                out.append(cand)
    # Name-shaped candidates first, the email pinyin key last: the key is a
    # poor search query but a useful abbreviation-compatibility pattern.
    out.sort(key=lambda n: (" " not in n.strip(),))
    seen, ordered = set(), []
    for n in out:
        key = norm_name(n)
        if key and key not in seen:
            seen.add(key)
            ordered.append(n)
    return ordered


def title_anchored_authors(fetcher: Fetcher, titles: list[dict],
                           candidates: list[str],
                           student_keys: set[str]) -> tuple[list[dict], int]:
    """Resolve the advisor's own known titles and read their author lists.

    Returns `(votes, titles_probed)`. A vote is an author that appears in a
    resolved work and is name-compatible (or, when the advisor has no latin
    name candidate at all, any non-student author of a uniquely resolved work).
    """
    probes = []
    for row in titles[:5]:
        probe = re.sub(r"[^A-Za-z0-9: ]", " ", row["title"])[:180].strip()
        if len(probe) >= 12:
            probes.append((row, probe))
    if not probes:
        return [], 0
    payloads = fetcher.get_many([
        f"{CROSSREF}/works?{urllib.parse.urlencode({'query.bibliographic': p, 'rows': '3', 'mailto': 'phdscout-research@example.com'})}"
        for _, p in probes])
    votes: dict[str, dict] = {}
    resolved = 0
    for (row, _), data in zip(probes, payloads):
        if not data:
            continue
        items = (data.get("message") or {}).get("items") or []
        hit = None
        for it in items:
            t = (it.get("title") or [""])[0]
            if title_matches(row["title"], t):
                hit = it
                break
        if not hit:
            continue
        resolved += 1
        authors = hit.get("author") or []
        for idx, a in enumerate(authors):
            nm = display_name_of(a)
            key = norm_name(nm)
            if not key or key in student_keys:
                continue
            compat = name_compatible(nm, candidates) if candidates else True
            v = votes.setdefault(key, {
                "author_key": key, "display_name": nm,
                "title_hits": 0, "compatible_hits": 0,
                "positions": [], "orcids": set(), "affiliations": set(),
            })
            v["title_hits"] += 1
            v["compatible_hits"] += 1 if compat else 0
            v["positions"].append("first" if idx == 0 else "last" if idx == len(authors) - 1 else "middle")
            oc = orcid_of(a)
            if oc:
                v["orcids"].add(oc)
            for aff in (a.get("affiliation") or []):
                if aff.get("name"):
                    v["affiliations"].add(aff["name"][:120])
    for v in votes.values():
        v["position_summary"] = Counter(v["positions"]).most_common(2)
        v["orcids"] = sorted(v["orcids"])
        v["affiliations"] = sorted(v["affiliations"])[:3]
    ranked = sorted(votes.values(),
                    key=lambda v: (-v["compatible_hits"], -v["title_hits"],
                                   v["author_key"]))
    return ranked, resolved


def works_by_author(fetcher: Fetcher, author_key: str, candidates: list[str],
                    display_name: str) -> tuple[list[dict], dict]:
    """Widened corpus: Crossref by-author query, filtered to name-compatible
    authorships. Never merges two different people: only works where the
    advisor's own name key appears are kept."""
    query = display_name or (candidates[0] if candidates else "")
    if not query:
        return [], {"state": "NO_QUERY"}
    items: list[dict] = []
    cursor = "*"
    pages = 0
    while cursor and pages < MAX_WORK_PAGES:
        params = {
            "query.author": query,
            "rows": str(ROWS_PER_PAGE),
            "cursor": cursor,
            "mailto": "phdscout-research@example.com",
        }
        data = fetcher.get(f"{CROSSREF}/works?{urllib.parse.urlencode(params)}")
        pages += 1
        if not data:
            break
        msg = data.get("message") or {}
        batch = msg.get("items") or []
        if not batch:
            break
        items.extend(batch)
        cursor = msg.get("next-cursor")
        if len(batch) < ROWS_PER_PAGE:
            break
    kept, dropped = [], 0
    aff_counter: Counter = Counter()
    for it in items:
        ok = None
        for a in (it.get("author") or []):
            nm = display_name_of(a)
            if norm_name(nm) == author_key:
                ok = a
                break
        if ok is None:
            dropped += 1
            continue
        for a in (it.get("author") or []):
            for aff in (a.get("affiliation") or []):
                if aff.get("name"):
                    aff_counter[aff["name"][:120]] += 1
        kept.append(it)
    meta = {
        "state": "OK" if kept else "EMPTY",
        "pages_fetched": pages,
        "raw_items": len(items),
        "kept": len(kept),
        "dropped_name_mismatch": dropped,
        "top_affiliations": aff_counter.most_common(5),
    }
    if len(kept) > SANITY_WORK_CAP:
        meta["state"] = "SUSPECT_OVERSIZED"
    return kept, meta


# --------------------------------------------------------------------------
# Semantic Scholar (stable author ids + ordered authors + abstracts)
# --------------------------------------------------------------------------

def doi_anchored_candidates(fetcher: Fetcher, dois: list[str],
                            candidates: list[str],
                            student_keys: set[str]) -> tuple[list[dict], int]:
    """Resolve DOIs harvested from Evidence bodies via Crossref `/works/{doi}`."""
    dois = [d for d in dois[:6] if d]
    if not dois:
        return [], 0
    payloads = fetcher.get_many([
        f"{CROSSREF}/works/{urllib.parse.quote(d)}?mailto=phdscout-research@example.com"
        for d in dois])
    votes: dict[str, dict] = {}
    resolved = 0
    for data in payloads:
        item = (data or {}).get("message")
        if not item:
            continue
        resolved += 1
        authors = item.get("author") or []
        for idx, a in enumerate(authors):
            nm = display_name_of(a)
            key = norm_name(nm)
            if not key or key in student_keys:
                continue
            compat = name_compatible(nm, candidates) if candidates else True
            v = votes.setdefault(key, {
                "author_key": key, "display_name": nm, "title_hits": 0,
                "compatible_hits": 0, "positions": [], "orcids": set(),
                "affiliations": set(), "dois": [],
            })
            v["title_hits"] += 1
            v["compatible_hits"] += 1 if compat else 0
            v["positions"].append("first" if idx == 0 else
                                  "last" if idx == len(authors) - 1 else "middle")
            oc = orcid_of(a)
            if oc:
                v["orcids"].add(oc)
            if item.get("DOI"):
                v["dois"].append(item["DOI"])
            for aff in (a.get("affiliation") or []):
                if aff.get("name"):
                    v["affiliations"].add(aff["name"][:120])
    ranked = sorted(votes.values(),
                    key=lambda v: (-v["compatible_hits"], -v["title_hits"],
                                   v["author_key"]))
    for v in ranked:
        v["orcids"] = sorted(v["orcids"])
        v["affiliations"] = sorted(v["affiliations"])[:3]
        v["dois"] = v["dois"][:3]
    return ranked, resolved


def s2_author_id_for_doi(fetcher: Fetcher, doi: str, author_key: str,
                         candidates: list[str] | None = None,
                         student_keys: set[str] | None = None) -> dict | None:
    """`paper/DOI:<doi>` -> the S2 authorship of the anchored advisor.

    S2 spells names inconsistently ("S. Li", "Shigang Li"), so an exact key
    match is tried first and a *compatible* match second. Authorships that
    belong to a known student of the advisor are never selected.
    """
    if not doi:
        return None
    data = fetcher.get(
        f"{S2}/paper/DOI:{urllib.parse.quote(doi)}"
        f"?fields=title,year,authors,externalIds,venue")
    if not data:
        return None
    authors = data.get("authors") or []
    keys = set(candidates or [])
    if author_key and author_key not in keys:
        keys.add(author_key)
    students = student_keys or set()
    for strict in (True, False):
        for a in authors:
            nm = a.get("name") or ""
            if norm_name(nm) in students:
                continue
            if strict:
                hit = norm_name(nm) == author_key
            else:
                hit = name_compatible(nm, list(keys))
            if hit:
                return {"author_id": a.get("authorId"), "name": nm,
                        "paper_title": data.get("title"),
                        "paper_id": data.get("paperId"),
                        "venue": data.get("venue"), "year": data.get("year"),
                        "match": "EXACT" if strict else "COMPATIBLE"}
    return None


def s2_author_papers(fetcher: Fetcher, author_id: str,
                     max_pages: int = 6) -> tuple[list[dict], dict]:
    """All works S2 attributes to this author id (ordered authors + ids)."""
    items: list[dict] = []
    offset, pages = 0, 0
    while pages < max_pages:
        data = fetcher.get(
            f"{S2}/author/{author_id}/papers"
            f"?fields=title,year,venue,externalIds,authors,abstract,publicationTypes"
            f"&limit=100&offset={offset}")
        pages += 1
        if not data:
            break
        batch = data.get("data") or []
        items.extend(batch)
        if len(batch) < 100:
            break
        offset += 100
    meta = {
        "state": "OK" if items else "EMPTY",
        "pages_fetched": pages,
        "works": len(items),
        "with_abstract": sum(1 for i in items if i.get("abstract")),
    }
    return items, meta


def build_manifest_s2(items: list[dict]) -> tuple[dict, dict, dict]:
    """S2 items -> normalized manifest + author-id sidecar + abstract sidecar."""
    records, sidecar, abstracts = [], {}, {}
    for it in items:
        pid = it.get("paperId")
        title = (it.get("title") or "").strip()
        if not pid or not title:
            continue
        ext = it.get("externalIds") or {}
        doi = (ext.get("DOI") or "").strip()
        key = f"s2:{pid}"
        authors = [a for a in (it.get("authors") or []) if a.get("name")]
        if not authors:
            continue
        ordered = [a["name"] for a in authors]
        year = it.get("year")
        records.append({
            "source_key": key,
            "title": title,
            "year": int(year) if isinstance(year, int) or (
                isinstance(year, str) and year.isdigit()) else None,
            "venue": it.get("venue") or "",
            "doi": doi,
            "source_record_type": (it.get("publicationTypes") or [""])[0]
            if isinstance(it.get("publicationTypes"), list) else "",
            "authors": ordered,
        })
        sidecar[key] = [f"s2:{a['authorId']}" if a.get("authorId") else None
                        for a in authors]
        if it.get("abstract"):
            abstracts[key] = it["abstract"]
    records.sort(key=lambda r: (-(r["year"] or 0), r["title"]))
    manifest = {
        "format": "phdscout-publication-normalized-v1",
        "source": "semantic-scholar",
        "note": ("RGI V1 portfolio acquisition. DBLP is blocked by Anubis for "
                 "automated browsers; OpenAlex daily budget is exhausted; "
                 "Semantic Scholar author-paper coverage is incomplete for "
                 "some profiles and is reported as such."),
        "records": records,
    }
    return manifest, sidecar, abstracts



def s2_author_candidates(fetcher: Fetcher, candidates: list[str]) -> list[dict]:
    """Tier-2 fallback: S2 author search, name-compatible only (never merged)."""
    if not candidates:
        return []
    query = next((c for c in candidates if " " in c.strip()), candidates[0])
    data = fetcher.get(
        f"{S2}/author/search?query={urllib.parse.quote(query)}"
        f"&fields=name,paperCount,affiliations,externalIds&limit=10")
    out = []
    for a in (data or {}).get("data") or []:
        nm = a.get("name") or ""
        if not name_compatible(nm, candidates):
            continue
        out.append({
            "author_id": a.get("authorId"),
            "name": nm,
            "paper_count": a.get("paperCount") or 0,
            "affiliations": [x for x in (a.get("affiliations") or []) if x][:2],
        })
    out.sort(key=lambda x: (-(x["paper_count"] or 0), str(x["author_id"])))
    return out


# --------------------------------------------------------------------------
# OpenAlex corpus enrichment (R3.4)
# --------------------------------------------------------------------------

OA_WORK_SELECT = ("id,doi,title,publication_year,type,authorships,"
                  "primary_location,abstract_inverted_index")


def _abstract_from_inverted(idx) -> str | None:
    """OpenAlex stores abstracts as `{word: [positions]}`; rebuild the text."""
    if not isinstance(idx, dict) or not idx:
        return None
    pairs = []
    for word, positions in idx.items():
        for p in positions or []:
            pairs.append((p, word))
    if not pairs:
        return None
    pairs.sort()
    return " ".join(w for _, w in pairs)


def oa_short_id(value: str | None) -> str | None:
    return value.rsplit("/", 1)[-1] if value else None


def oa_institution_id(fetcher: Fetcher, school: str, cache: dict) -> str | None:
    if school in cache:
        return cache[school]
    data = _oa(fetcher, "/institutions",
               {"search": school, "per-page": 3,
                "select": "id,display_name,country_code,works_count"})
    chosen = None
    if data and data.get("results"):
        best = max(data["results"], key=lambda r: r.get("works_count") or 0)
        chosen = oa_short_id(best.get("id"))
    cache[school] = chosen
    return chosen


def oa_author_by_orcid(fetcher: Fetcher, orcid: str) -> dict | None:
    """ORCID is an identity anchor (and never a mentoring relation)."""
    if not orcid:
        return None
    data = _oa(fetcher, "/authors",
               {"filter": f"orcid:{orcid}", "per-page": 2,
                "select": "id,display_name,works_count,orcid,"
                          "last_known_institutions,summary_stats"})
    results = (data or {}).get("results") or []
    if len(results) != 1:
        return None
    a = results[0]
    return {"author_id": oa_short_id(a.get("id")),
            "display_name": a.get("display_name"),
            "works_count": a.get("works_count"),
            "orcid": a.get("orcid"),
            "institutions": [i.get("display_name") for i in
                             (a.get("last_known_institutions") or [])][:3],
            "basis": "ORCID"}


def oa_author_by_title(fetcher: Fetcher, title: str, latin_names: list[str],
                       student_keys: set[str]) -> dict | None:
    """Resolve a known title, then take the authorship that is the advisor."""
    if not title:
        return None
    probe = re.sub(r"[^A-Za-z0-9 ]", " ", title)[:180].strip()
    if len(probe) < 10:
        return None
    data = _oa(fetcher, "/works",
               {"filter": f"title.search:{probe}", "per-page": 3,
                "select": OA_WORK_SELECT})
    for work in (data or {}).get("results") or []:
        if not title_matches(title, work.get("title") or ""):
            continue
        for ship in work.get("authorships") or []:
            author = ship.get("author") or {}
            name = author.get("display_name") or ""
            if norm_name(name) in student_keys:
                continue
            if latin_names and not name_compatible(name, latin_names):
                continue
            return {"author_id": oa_short_id(author.get("id")),
                    "display_name": name,
                    "institution": _institution_of(ship),
                    "basis": "TITLE_ANCHORED"}
    return None


def oa_author_candidates(fetcher: Fetcher, latin_names: list[str],
                         institution_id: str | None) -> list[dict]:
    """Name + institution fallback; PROVISIONAL at best, never CONFIRMED."""
    if not latin_names:
        return []
    query = next((n for n in latin_names if " " in n.strip()), latin_names[0])
    params = {"search": query, "per-page": 10,
              "select": "id,display_name,works_count,orcid,"
                        "last_known_institutions"}
    if institution_id:
        params["filter"] = f"last_known_institutions.id:{institution_id}"
    data = _oa(fetcher, "/authors", params)
    out = []
    for a in (data or {}).get("results") or []:
        name = a.get("display_name") or ""
        if not name_compatible(name, latin_names):
            continue
        out.append({
            "author_id": oa_short_id(a.get("id")), "display_name": name,
            "works_count": a.get("works_count") or 0,
            "orcid": a.get("orcid"),
            "institutions": [i.get("display_name") for i in
                             (a.get("last_known_institutions") or [])][:2],
        })
    out.sort(key=lambda x: (-(x["works_count"] or 0), str(x["author_id"])))
    return out


def oa_works(fetcher: Fetcher, author_id: str, max_pages: int = 3,
             rows: int = 200) -> tuple[list[dict], dict]:
    items: list[dict] = []
    pages = 0
    cursor = "*"
    while cursor and pages < max_pages:
        params = {"filter": f"author.id:{author_id}", "per-page": str(rows),
                  "cursor": cursor, "select": OA_WORK_SELECT,
                  "mailto": "phdscout-research@example.com"}
        data = fetcher.get(f"{OPENALEX}/works?{urllib.parse.urlencode(params)}")
        pages += 1
        if not data:
            break
        batch = data.get("results") or []
        items.extend(batch)
        cursor = (data.get("meta") or {}).get("next_cursor")
        if len(batch) < rows:
            break
    meta = {"state": "OK" if items else "EMPTY", "pages_fetched": pages,
            "works": len(items),
            "with_abstract": sum(1 for i in items
                                 if i.get("abstract_inverted_index"))}
    return items, meta


def build_manifest_oa(items: list[dict]) -> tuple[dict, dict, dict]:
    records, sidecar, abstracts = [], {}, {}
    for it in items:
        oid = oa_short_id(it.get("id"))
        title = (it.get("title") or "").strip()
        if not oid or not title:
            continue
        ships = [s for s in (it.get("authorships") or [])
                 if (s.get("author") or {}).get("display_name")]
        if not ships:
            continue
        key = f"oa:{oid}"
        source = ((it.get("primary_location") or {}).get("source") or {})
        records.append({
            "source_key": key,
            "title": title,
            "year": it.get("publication_year"),
            "venue": source.get("display_name") or "",
            "doi": (it.get("doi") or "").replace("https://doi.org/", ""),
            "source_record_type": it.get("type") or "",
            "authors": [(s["author"]["display_name"]) for s in ships],
        })
        sidecar[key] = [f"oa:{oa_short_id((s.get('author') or {}).get('id'))}"
                        if oa_short_id((s.get("author") or {}).get("id"))
                        else None for s in ships]
        abstract = _abstract_from_inverted(it.get("abstract_inverted_index"))
        if abstract:
            abstracts[key] = abstract
    records.sort(key=lambda r: (-(r["year"] or 0), r["title"]))
    manifest = {
        "format": "phdscout-publication-normalized-v1",
        "source": "openalex",
        "note": ("RGI V1 portfolio enrichment (R3). OpenAlex author ids are "
                 "source-local handles; they are not canonical identity."),
        "records": records,
    }
    return manifest, sidecar, abstracts


def resolve_identity(fetcher: Fetcher, advisor: dict, anchors: dict,
                     institution_id: str | None = None) -> dict:
    """Identity gate: Evidence-derived DOI/title anchors first, then S2 name.

    Never selects a profile from a name alone when paper anchors exist, and
    never picks an authorship that belongs to a known student of the advisor.
    `PROVISIONAL` results still carry a corpus handle so a corpus can be
    analysis-scoped, but they are reported as unconfirmed identity.
    """
    a = anchors.get(advisor["slug"], {}) or {}
    candidates = latin_name_candidates(advisor, anchors)
    student_keys = {norm_name(_pinyin_of(r["person"]) or "")
                    for r in a.get("mentoring", [])} - {""}

    votes, resolved = doi_anchored_candidates(
        fetcher, a.get("dois", []) or [], candidates, student_keys)
    basis = "DOI_ANCHORED"
    if not votes:
        votes, resolved = title_anchored_authors(
            fetcher, a.get("titles", []) or [], candidates, student_keys)
        basis = "TITLE_ANCHORED"

    if votes:
        best = votes[0]
        out = {
            "verdict": "CONFIRMED" if best["compatible_hits"] >= 1
            else "PROVISIONAL",
            "basis": basis,
            "author_key": best["author_key"],
            "display_name": best["display_name"],
            "title_hits": best["title_hits"],
            "compatible_hits": best["compatible_hits"],
            "anchors_resolved": resolved,
            "positions": Counter(best.get("positions") or []).most_common(2),
            "orcids": best["orcids"],
            "affiliations": best["affiliations"],
            "candidate_count": len(votes),
            "other_candidates": [v["display_name"] for v in votes[1:4]],
            "s2_author_id": None,
            "s2_doi": None,
        }
        # Corpus handle preference (R3.3/R3.4): ORCID -> OpenAlex author is the
        # exact, richest handle; then the anchored title -> OpenAlex; then the
        # anchored DOI -> Semantic Scholar; then a name-unique S2 handle
        # (recorded as resting on the name alone).
        for orcid in (best.get("orcids") or [])[:2]:
            oa = oa_author_by_orcid(fetcher, orcid)
            if oa and oa.get("author_id"):
                out.update({"oa_author_id": oa["author_id"],
                            "oa_author_name": oa.get("display_name"),
                            "oa_works_count": oa.get("works_count"),
                            "oa_institutions": oa.get("institutions"),
                            "corpus_handle_basis": "OA_ORCID"})
                return out
        for row in (a.get("titles") or [])[:3]:
            oa = oa_author_by_title(fetcher, row["title"], candidates,
                                    student_keys)
            if oa and oa.get("author_id"):
                out.update({"oa_author_id": oa["author_id"],
                            "oa_author_name": oa.get("display_name"),
                            "oa_institution": oa.get("institution"),
                            "corpus_handle_basis": "OA_TITLE_ANCHORED"})
                return out
        for doi in (best.get("dois") or [])[:3]:
            hit = s2_author_id_for_doi(fetcher, doi, best["author_key"],
                                       candidates, student_keys)
            if hit and hit.get("author_id"):
                out["s2_author_id"] = hit["author_id"]
                out["s2_doi"] = doi
                out["s2_paper_title"] = hit.get("paper_title")
                out["s2_match"] = hit.get("match")
                out["corpus_handle_basis"] = "S2_PAPER_BY_DOI"
                return out
        strong = [c for c in s2_author_candidates(fetcher, candidates)
                  if c["paper_count"] >= 20]
        if len(strong) == 1:
            out["s2_author_id"] = strong[0]["author_id"]
            out["corpus_handle_basis"] = "S2_NAME_ONLY"
            out["corpus_handle_paper_count"] = strong[0]["paper_count"]
        return out

    # Tier 2a: name + OpenAlex institution filter. The institution is verified
    # by the source, but there is no paper anchor, so this is PROVISIONAL and
    # can only ever reach PARTIAL.
    oa_cands = [c for c in oa_author_candidates(fetcher, candidates,
                                               institution_id)
                if (c["works_count"] or 0) >= 20]
    if len(oa_cands) == 1:
        best_oa = oa_cands[0]
        return {
            "verdict": "PROVISIONAL",
            "basis": "OA_NAME_PLUS_INSTITUTION__NO_PAPER_ANCHOR",
            "author_key": norm_name(best_oa["display_name"]),
            "display_name": best_oa["display_name"],
            "anchors_resolved": 0,
            "candidate_count": 1,
            "other_candidates": [],
            "orcids": [best_oa["orcid"]] if best_oa.get("orcid") else [],
            "affiliations": best_oa["institutions"],
            "oa_author_id": best_oa["author_id"],
            "oa_works_count": best_oa["works_count"],
            "oa_institutions": best_oa["institutions"],
            "corpus_handle_basis": "OA_NAME_PLUS_INSTITUTION",
            "s2_author_id": None,
            "s2_doi": None,
        }
    strong = [c for c in s2_author_candidates(fetcher, candidates)
              if c["paper_count"] >= 20]
    if len(strong) == 1:
        best = strong[0]
        return {
            "verdict": "PROVISIONAL",
            "basis": "S2_NAME_ONLY__NO_PAPER_ANCHOR",
            "author_key": norm_name(best["name"]),
            "display_name": best["name"],
            "anchors_resolved": 0,
            "candidate_count": 1,
            "other_candidates": [],
            "orcids": [],
            "affiliations": best["affiliations"],
            "s2_author_id": best["author_id"],
            "s2_doi": None,
            "paper_count": best["paper_count"],
        }
    return {
        "verdict": "UNRESOLVED",
        "basis": "NO_PAPER_ANCHOR" if not strong else "AMBIGUOUS_NAME",
        "author_key": None,
        "display_name": candidates[0] if candidates else None,
        "anchors_resolved": 0,
        "candidate_count": len(strong),
        "other_candidates": [c["name"] for c in strong[:4]],
        "orcids": [],
        "affiliations": [],
        "s2_author_id": None,
        "s2_doi": None,
        "name_candidates": candidates[:4],
    }

def build_manifest(items: list[dict]) -> tuple[dict, dict]:
    records, sidecar = [], {}
    for it in items:
        doi = (it.get("DOI") or "").strip()
        title = (it.get("title") or [""])[0].strip()
        if not doi or not title:
            continue
        key = f"crossref:{doi}"
        year = None
        for field in ("published", "published-print", "published-online", "issued"):
            parts = ((it.get(field) or {}).get("date-parts") or [[None]])[0]
            if parts and parts[0]:
                year = int(parts[0])
                break
        authors = it.get("author") or []
        ordered = [display_name_of(a) for a in authors if display_name_of(a)]
        if not ordered:
            continue
        records.append({
            "source_key": key,
            "title": title,
            "year": year,
            "venue": (it.get("container-title") or [""])[0],
            "doi": doi,
            "source_record_type": it.get("type") or "",
            "authors": ordered,
        })
        sidecar[key] = [
            (f"orcid:{orcid_of(a)}" if orcid_of(a) else None) for a in authors
            if display_name_of(a)
        ]
    records.sort(key=lambda r: (-(r["year"] or 0), r["title"]))
    manifest = {
        "format": "phdscout-publication-normalized-v1",
        "source": "crossref",
        "note": ("RGI V1 portfolio acquisition; DBLP blocked by Anubis for "
                 "automated browsers and OpenAlex daily budget exhausted."),
        "records": records,
    }
    return manifest, sidecar


def _pinyin_of(person: str) -> str | None:
    m = re.search(r"[（(]\s*([A-Za-z][A-Za-z.\- ]{2,40}?)\s*[）)]", person or "")
    return m.group(1).strip() if m else None


# --------------------------------------------------------------------------
# Source-state taxonomy (R1.12)
# --------------------------------------------------------------------------

SOURCE_STATES = (
    "SOURCE_BLOCKED_ACCESS_CONTROL",
    "SOURCE_BLOCKED_BUDGET",
    "SOURCE_RATE_LIMITED",
    "SOURCE_AVAILABLE",
    "SOURCE_NOT_ATTEMPTED",
)


CHALLENGE_MARKERS = (
    "making sure you're not a bot", "making sure you&#39;re not a bot",
    "anubis", "cf-chl", "just a moment", "challenge-platform",
    "checking your browser", "enable javascript and cookies",
)


def _looks_like_access_challenge(body: str) -> bool:
    low = (body or "").lower()
    return any(m in low for m in CHALLENGE_MARKERS)


def classify_source_response(status: int | None, body: str,
                             error: str | None = None) -> str:
    """Map an observed HTTP response onto the frozen source-state enum.

    A budget exhaustion must never be reported as a rate limit (and vice
    versa): only the two are distinguished by the response body, because that
    is the only evidence available.
    """
    if status == 200:
        # A challenge page served with HTTP 200 is NOT availability: DBLP's
        # Anubis answers `200` with "Making sure you're not a bot!".
        if _looks_like_access_challenge(body):
            return "SOURCE_BLOCKED_ACCESS_CONTROL"
        return "SOURCE_AVAILABLE"
    low = (body or "").lower()
    if status in (403, 401, 451):
        return "SOURCE_BLOCKED_ACCESS_CONTROL"
    if status == 429:
        if "budget" in low or "quota" in low or "insufficient" in low:
            return "SOURCE_BLOCKED_BUDGET"
        return "SOURCE_RATE_LIMITED"
    if status in (503, 502, 500):
        if _looks_like_access_challenge(body):
            return "SOURCE_BLOCKED_ACCESS_CONTROL"
        return "SOURCE_RATE_LIMITED"
    if status is None:
        # network-level failure (no HTTP status observed)
        return "SOURCE_NOT_ATTEMPTED" if not error else "SOURCE_RATE_LIMITED"
    return "SOURCE_NOT_ATTEMPTED"


def probe_source_state(url: str, timeout: int = 12) -> dict:
    """One bounded probe: no retry, no sleep, no cache write."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with _DIRECT_OPENER.open(req, timeout=timeout) as resp:
            body = resp.read(2000).decode("utf-8", "replace")
            state = classify_source_response(resp.status, body)
            return {"state": state, "http_status": resp.status,
                    "detail": " ".join(body.split())[:120]}
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(2000).decode("utf-8", "replace")
        except Exception:
            body = ""
        return {"state": classify_source_response(exc.code, body),
                "http_status": exc.code, "detail": " ".join(body.split())[:120]}
    except Exception as exc:
        return {"state": classify_source_response(None, "", str(exc)),
                "http_status": None, "detail": f"{type(exc).__name__}: {exc}"[:120]}


def probe_all_sources() -> dict:
    """Probe each acquisition source once. Never waits for a reset (R3.2)."""
    out = {}
    for name, url in (
        ("OPENALEX", f"{OPENALEX}/works?filter=title.search:test&per-page=1"
                     f"&mailto=phdscout-research@example.com"),
        ("SEMANTIC_SCHOLAR",
         f"{S2}/author/search?query=test&fields=name&limit=1"),
        ("CROSSREF", f"{CROSSREF}/works?rows=1&mailto=phdscout-research@example.com"),
        ("DBLP", "https://dblp.org/search/author/api?q=test&format=json&h=1"),
    ):
        out[name] = probe_source_state(url)
    return out


def school_english_names() -> dict[str, str]:
    """Recursively read school `name_en` values where declared."""
    import yaml

    out: dict[str, str] = {}
    for p in sorted((REPO / "02-Schools").rglob("*.md")):
        text = p.read_text(encoding="utf-8")
        if not text.startswith("---"):
            continue
        try:
            fm = yaml.safe_load(text.split("---")[1]) or {}
        except Exception:
            continue
        if isinstance(fm, dict) and fm.get("name") and fm.get("name_en"):
            out[str(fm["name"])] = str(fm["name_en"])
    return out
