from __future__ import annotations

from .base import Extractor, GenericSelectorExtractor
from .uestc_advisor_catalog import UestcAdvisorCatalogExtractor


EXTRACTORS: tuple[type[Extractor], ...] = (UestcAdvisorCatalogExtractor,)


def choose_extractor(url: str, html: str, selector: str | None = None) -> Extractor | None:
    if selector:
        return GenericSelectorExtractor(selector)
    for extractor_type in EXTRACTORS:
        if extractor_type.matches(url, html):
            return extractor_type()
    return None
