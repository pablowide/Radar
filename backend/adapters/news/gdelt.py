"""GDELT DOC 2.0 API (gratuita). Límite del servidor: 1 consulta cada 5 segundos.
Se usa intervalo de 6 s y, ante 429, se pausa la fuente respetando el límite."""
from __future__ import annotations

from datetime import datetime, timedelta

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register
from backend.services.catalog import country_by_code

API = "https://api.gdeltproject.org/api/v2/doc/doc"


def _dt(v):
    try:
        return datetime.strptime(v, "%Y%m%dT%H%M%SZ")
    except (TypeError, ValueError):
        return None


@register
class Gdelt(SourceAdapter):
    key = "gdelt_doc"
    engine = "M10"
    min_interval = 6.0

    def hosts(self):
        return ["api.gdeltproject.org"]

    def build_query(self, terms: list[str], countries: list[str] | None = None, lang: list[str] | None = None) -> str:
        parts = []
        quoted = [f'"{t}"' if " " in t else t for t in terms if t]
        if len(quoted) == 1:
            parts.append(quoted[0])
        elif quoted:
            parts.append("(" + " OR ".join(quoted) + ")")
        if countries:
            gd = [country_by_code(c).get("gdelt") for c in countries if country_by_code(c)]
            gd = [g for g in gd if g]
            if len(gd) == 1:
                parts.append(f"sourcecountry:{gd[0]}")
            elif gd:
                parts.append("(" + " OR ".join(f"sourcecountry:{g}" for g in gd) + ")")
        if lang:
            ll = {"es": "spanish", "en": "english", "fr": "french"}
            ls = [ll[l] for l in lang if l in ll]
            if len(ls) == 1:
                parts.append(f"sourcelang:{ls[0]}")
            elif ls:
                parts.append("(" + " OR ".join(f"sourcelang:{l}" for l in ls) + ")")
        return " ".join(parts)

    def search(self, terms: list[str], countries: list[str] | None = None, lang: list[str] | None = None,
               timespan: str = "7d", maxrecords: int = 75, **_):
        q = self.build_query(terms, countries, lang)
        r = self.http.get(API, params={"query": q, "mode": "ArtList", "format": "json", "maxrecords": maxrecords,
                                       "timespan": timespan, "sort": "DateDesc"}, api=True,
                          cache_ttl=timedelta(hours=6))
        txt = r.text.strip()
        if not txt or txt == "{}":
            return
        if not txt.startswith("{"):
            # GDELT devuelve mensajes de error en texto plano (consulta muy corta, sintaxis, etc.)
            raise ValueError(f"GDELT: {txt[:200]}")
        for a in r.json().get("articles", []):
            yield Record(kind="news", data={
                "title": a.get("title"), "summary": None, "url": a.get("url"), "published_at": _dt(a.get("seendate")),
                "source_key": self.key, "source_domain": a.get("domain"), "language": a.get("language"),
                "source_country": a.get("sourcecountry"), "query": q},
                source_url=a.get("url"), published_at=_dt(a.get("seendate")), method="api", excerpt=a.get("title"))

    def healthcheck(self):
        items = list(self.search(["publicidad"], countries=["AR"], timespan="3d", maxrecords=5))
        if items:
            return Health(OPERATIVO, f"{len(items)} artículos de prueba; último {items[0].published_at}", len(items))
        return Health(CAIDA, "Sin resultados en la consulta de prueba")
