from __future__ import annotations

import io
import socket
import urllib.error

import pytest

from phdscout_discovery.manifest import parse_manifest_data
from phdscout_discovery.provider import OpenAlexClient, ProviderError


class Response:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


def manifest(max_pages=3, corpus="core"):
    return parse_manifest_data({
        "format": "phdscout-openalex-query-v1",
        "corpus": corpus,
        "institution_ids": ["https://openalex.org/I1"],
        "from_year": 2022, "to_year": 2026,
        "queries": [{"id": "gpu", "search": "GPU"}],
        "per_page": 100, "max_pages_per_query": max_pages,
    })


def payload(work_id: int, cursor):
    cursor_json = "null" if cursor is None else f'"{cursor}"'
    return Response((f'{{"meta":{{"next_cursor":{cursor_json}}},'
                     f'"results":[{{"id":"https://openalex.org/W{work_id}",'
                     '"title":"X","publication_year":2025,"type":"article",'
                     '"doi":null,"authorships":[]}]}' ).encode())


def test_cursor_pagination():
    responses = iter([payload(1, "next"), payload(2, None)])
    client = OpenAlexClient(opener=lambda *_a, **_k: next(responses), sleeper=lambda _: None)
    out = client.fetch(manifest(), retrieved_at="fixed")
    assert out["pages_fetched"] == 2
    assert out["unique_work_count"] == 2
    assert out["truncated"] is False


def test_429_retry():
    calls = []
    def opener(request, **_kwargs):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(request.full_url, 429, "rate", {}, io.BytesIO())
        return payload(1, None)
    client = OpenAlexClient(opener=opener, sleeper=lambda _: None)
    assert client.fetch(manifest())["unique_work_count"] == 1
    assert len(calls) == 2


def test_5xx_retry_is_bounded():
    calls = []
    def opener(request, **_kwargs):
        calls.append(request)
        raise urllib.error.HTTPError(request.full_url, 503, "down", {}, io.BytesIO())
    client = OpenAlexClient(opener=opener, sleeper=lambda _: None, max_retries=2)
    with pytest.raises(ProviderError):
        client.fetch(manifest())
    assert len(calls) == 3


def test_timeout_failure():
    client = OpenAlexClient(opener=lambda *_a, **_k: (_ for _ in ()).throw(socket.timeout()),
                            sleeper=lambda _: None, max_retries=1)
    with pytest.raises(ProviderError):
        client.fetch(manifest())


def test_max_pages_truncation():
    client = OpenAlexClient(opener=lambda *_a, **_k: payload(1, "still-more"),
                            sleeper=lambda _: None)
    out = client.fetch(manifest(max_pages=1))
    assert out["truncated"] is True
    assert any(w["code"] == "TRUNCATED_QUERY" for w in out["warnings"])


def test_api_key_is_bearer_header_not_url():
    seen = []
    def opener(request, **_kwargs):
        seen.append(request)
        return payload(1, None)
    OpenAlexClient(api_key="secret", opener=opener).fetch(manifest())
    assert seen[0].get_header("Authorization") == "Bearer secret"
    assert "secret" not in seen[0].full_url


@pytest.mark.parametrize("corpus", ["core", "expansion", "all"])
def test_request_contains_explicit_corpus_and_snapshot_retains_it(corpus):
    seen = []
    def opener(request, **_kwargs):
        seen.append(request)
        return payload(1, None)
    out = OpenAlexClient(opener=opener).fetch(manifest(corpus=corpus))
    assert f"corpus={corpus}" in seen[0].full_url
    assert out["query_manifest"]["corpus"] == corpus


def test_target_filter_mismatch_is_observable():
    client = OpenAlexClient(opener=lambda *_a, **_k: payload(1, None),
                            sleeper=lambda _: None)
    out = client.fetch(manifest())
    assert any(w["code"] == "TARGET_INSTITUTION_FILTER_MISMATCH"
               for w in out["warnings"])
