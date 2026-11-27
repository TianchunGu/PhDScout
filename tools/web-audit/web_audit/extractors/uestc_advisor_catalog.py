from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from ..models import Item
from .base import Extractor


class UestcAdvisorCatalogExtractor(Extractor):
    """Extract the official UESTC admissions advisor table without fixed counts."""

    name = "uestc_advisor_catalog"
    global_ordinals = True

    @classmethod
    def matches(cls, url: str, html: str) -> bool:
        parsed = urlparse(url)
        return (
            parsed.hostname == "yzbm.uestc.edu.cn"
            and parsed.path.rstrip("/").endswith("/zsml/showssDs")
        ) or ("导师代码" in html and "导师姓名" in html and "序号" in html)

    def extract(self, url: str, html: str) -> list[Item]:
        soup = BeautifulSoup(html, "lxml")
        items: list[Item] = []
        for row in soup.select("tr"):
            cells = row.find_all(["td", "th"])
            values = [" ".join(cell.stripped_strings) for cell in cells]
            if len(values) < 3 or not values[0].isdigit() or not values[1].isdigit():
                continue
            ordinal = int(values[0])
            code = values[1]
            name = values[2]
            anchor = cells[2].find("a", href=True)
            href = urljoin(url, anchor["href"]) if anchor else None
            items.append(
                Item(
                    key=code,
                    text=name,
                    ordinal=ordinal,
                    url=href,
                    data={"advisor_code": code, "advisor_name": name},
                )
            )
        return items
