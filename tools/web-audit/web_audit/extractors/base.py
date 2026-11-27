from __future__ import annotations

from abc import ABC, abstractmethod
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ..models import Item


class Extractor(ABC):
    name = "base"
    global_ordinals = False

    @classmethod
    @abstractmethod
    def matches(cls, url: str, html: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def extract(self, url: str, html: str) -> list[Item]:
        raise NotImplementedError


class GenericSelectorExtractor(Extractor):
    name = "generic_selector"

    def __init__(self, selector: str):
        self.selector = selector

    @classmethod
    def matches(cls, url: str, html: str) -> bool:
        return False

    def extract(self, url: str, html: str) -> list[Item]:
        soup = BeautifulSoup(html, "lxml")
        items: list[Item] = []
        for index, node in enumerate(soup.select(self.selector), start=1):
            text = " ".join(node.stripped_strings)
            link = node.get("href") if node.name == "a" else None
            if link is None:
                anchor = node.find("a", href=True)
                link = anchor.get("href") if anchor else None
            key = str(node.get("data-id") or link or text or index)
            items.append(
                Item(
                    key=key,
                    text=text,
                    ordinal=index,
                    url=urljoin(url, link) if link else None,
                )
            )
        return items
