from __future__ import annotations

import copy

import pytest

from phdscout_discovery.manifest import ManifestError, parse_manifest_data


def valid():
    return {"format": "phdscout-openalex-query-v1", "corpus": "core",
            "institution_ids": ["https://openalex.org/I123"],
            "from_year": 2022, "to_year": 2026,
            "queries": [{"id": "gpu", "search": "GPU computing"}],
            "per_page": 100, "max_pages_per_query": 5}


def test_valid_manifest():
    manifest = parse_manifest_data(valid())
    assert manifest.institution_ids == ("https://openalex.org/I123",)
    assert manifest.corpus == "core"
    assert manifest.queries[0].search == "GPU computing"


@pytest.mark.parametrize("mutator", [
    lambda d: d.pop("format"),
    lambda d: d.pop("corpus"),
    lambda d: d.pop("institution_ids"),
    lambda d: d.update(institution_ids=[]),
    lambda d: d.update(queries=[]),
    lambda d: d.update(queries=[{"id": "x", "search": "a"},
                                {"id": "x", "search": "b"}]),
    lambda d: d.update(from_year=2027, to_year=2026),
    lambda d: d.update(per_page=101),
    lambda d: d.update(max_pages_per_query=0),
])
def test_invalid_manifests(mutator):
    data = copy.deepcopy(valid())
    mutator(data)
    with pytest.raises(ManifestError):
        parse_manifest_data(data)


def test_invalid_institution_id():
    data = valid()
    data["institution_ids"] = ["Zhejiang University"]
    with pytest.raises(ManifestError):
        parse_manifest_data(data)


@pytest.mark.parametrize("corpus", ["core", "expansion", "all"])
def test_valid_corpus_values(corpus):
    data = valid()
    data["corpus"] = corpus
    assert parse_manifest_data(data).corpus == corpus


@pytest.mark.parametrize("corpus", ["", "auto", "default", "unknown", None])
def test_invalid_corpus_values(corpus):
    data = valid()
    data["corpus"] = corpus
    with pytest.raises(ManifestError):
        parse_manifest_data(data)
