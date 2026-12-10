"""Listas simples en páginas públicas (p.ej. entidades de una cámara o bolsa).
Se usan para DESCUBRIR fuentes sectoriales (cámaras, asociaciones), no empresas."""
from __future__ import annotations

import re
from datetime import timedelta

from bs4 import BeautifulSoup

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register

ORG_RE = re.compile(r"(c[aá]mara|asociaci[oó]n|sociedad|centro|federaci[oó]n|confederaci|bolsa|uni[oó]n|cooperativ)", re.I)


@register
class HtmlList(SourceAdapter):
    key = "html_list"
    engine = "M03"

    def search(self, **_):
        url = self.cfg["url"]
        html = self.http.get(url, cache_ttl=timedelta(days=7)).text
        soup = BeautifulSoup(html, "lxml")
        main = soup.find("main") or soup
        seen = set()
        sel = self.cfg.get("selector")
        elements = soup.select(sel) if sel else main.find_all(["li", "p", "h3", "h4"])
        for li in elements:
            t = re.sub(r"\s+", " ", li.get_text(" ", strip=True)).strip(" -")
            if t.startswith("@") or "derechos reservados" in t.lower():
                continue
            if 6 < len(t) < 140 and ORG_RE.search(t) and t not in seen:
                seen.add(t)
                a = li if li.name == "a" and li.get("href") else li.find("a", href=True)
                yield Record(kind="org_mention", data={"name": t, "href": a["href"] if a else None,
                                                        "listed_by": self.cfg.get("name"), "industries": self.cfg.get("industries", []),
                                                        "countries": self.cfg.get("countries", [])},
                             source_url=url, method="html", excerpt=t)

    def healthcheck(self):
        n = len(list(self.search()))
        return Health(OPERATIVO if n else CAIDA, f"{n} entidades listadas", n)
