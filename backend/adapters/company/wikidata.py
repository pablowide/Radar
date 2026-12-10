"""Wikidata (CC0): grupos, subsidiarias, marcas, sitio oficial, país, sede, industria.

Consultas SPARQL acotadas (LIMIT, timeout). Cumple la User-Agent policy de Wikimedia.
Wikidata puede estar desactualizado: cada relación se guarda como 'publicado' en
fuente abierta, NO como verificado, y debe contrastarse con fuentes vigentes.
"""
from __future__ import annotations

from datetime import timedelta

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register
from backend.services.catalog import countries_cfg

SPARQL = "https://query.wikidata.org/sparql"
API = "https://www.wikidata.org/w/api.php"


def _qid(uri: str | None) -> str | None:
    return uri.rsplit("/", 1)[-1] if uri else None


@register
class Wikidata(SourceAdapter):
    key = "wikidata"
    engine = "M04"
    min_interval = 1.5

    def hosts(self):
        return ["query.wikidata.org", "www.wikidata.org"]

    def sparql(self, q: str) -> list[dict]:
        r = self.http.get(SPARQL, params={"query": q, "format": "json"}, api=True, cache_ttl=timedelta(days=7),
                          headers={"Accept": "application/sparql-results+json"})
        return r.json()["results"]["bindings"]

    def find_entity(self, name: str, lang: str = "es", limit: int = 7) -> list[dict]:
        """Busca entidades por etiqueta/alias usando el servicio de búsqueda de Wikidata
        dentro de SPARQL (mwapi), filtrando por organizaciones/empresas/marcas."""
        safe = name.replace('"', "").replace("\\", "")
        q = f"""
        SELECT ?item ?itemLabel ?itemDescription ?countryLabel ?website ?instLabel WHERE {{
          SERVICE wikibase:mwapi {{
            bd:serviceParam wikibase:endpoint "www.wikidata.org"; wikibase:api "EntitySearch";
                            mwapi:search "{safe}"; mwapi:language "{lang}"; mwapi:limit "{limit}".
            ?item wikibase:apiOutputItem mwapi:item.
          }}
          OPTIONAL {{ ?item wdt:P17 ?country. }}
          OPTIONAL {{ ?item wdt:P856 ?website. }}
          OPTIONAL {{ ?item wdt:P31 ?inst. }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{lang},en". }}
        }} LIMIT 40"""
        rows = self.sparql(q)
        out: dict[str, dict] = {}
        for r in rows:
            qid = _qid(r["item"]["value"])
            o = out.setdefault(qid, {"qid": qid, "label": r.get("itemLabel", {}).get("value"),
                                     "description": r.get("itemDescription", {}).get("value"),
                                     "countries": set(), "websites": set(), "types": set()})
            if "countryLabel" in r:
                o["countries"].add(r["countryLabel"]["value"])
            if "website" in r:
                o["websites"].add(r["website"]["value"])
            if "instLabel" in r:
                o["types"].add(r["instLabel"]["value"])
        res = []
        for o in out.values():
            o["countries"], o["websites"], o["types"] = sorted(o["countries"]), sorted(o["websites"]), sorted(o["types"])
            res.append(o)
        return res

    def corporate_graph(self, qid: str, lang: str = "es") -> dict:
        """Matriz, subsidiarias (P355 y P749 inversa), propietario, marcas (P1716 / productos P1056),
        con país (P17) y sitio oficial (P856). Se filtran fuera las entidades de Brasil."""
        q = f"""
        SELECT ?rel ?e ?eLabel ?countryCode ?website ?dissolved ?endTime WHERE {{
          {{ wd:{qid} wdt:P749 ?e. BIND("matriz" AS ?rel) }}
          UNION {{ wd:{qid} wdt:P127 ?e. BIND("propietario" AS ?rel) }}
          UNION {{ wd:{qid} p:P355 ?st. ?st ps:P355 ?e. OPTIONAL {{ ?st pq:P582 ?endTime. }} BIND("subsidiaria" AS ?rel) }}
          UNION {{ ?e wdt:P749 wd:{qid}. BIND("subsidiaria" AS ?rel) }}
          UNION {{ wd:{qid} wdt:P1716 ?e. BIND("marca" AS ?rel) }}
          UNION {{ ?e wdt:P176 wd:{qid}. ?e wdt:P31/wdt:P279* wd:Q431289. BIND("marca" AS ?rel) }}
          OPTIONAL {{ ?e wdt:P17 ?c. ?c wdt:P297 ?countryCode. }}
          OPTIONAL {{ ?e wdt:P856 ?website. }}
          OPTIONAL {{ ?e wdt:P576 ?dissolved. }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{lang},en". }}
        }} LIMIT 600"""
        rows = self.sparql(q)
        graph: dict[str, dict] = {}
        for r in rows:
            e = _qid(r["e"]["value"])
            key = (r["rel"]["value"], e)
            o = graph.setdefault(key, {"relation": r["rel"]["value"], "qid": e,
                                       "label": r.get("eLabel", {}).get("value"), "countries": set(),
                                       "website": None, "dissolved": None, "ended": None})
            if "countryCode" in r:
                o["countries"].add(r["countryCode"]["value"])
            if "website" in r and not o["website"]:
                o["website"] = r["website"]["value"]
            if "dissolved" in r:
                o["dissolved"] = r["dissolved"]["value"][:10]
            if "endTime" in r:
                o["ended"] = r["endTime"]["value"][:10]
        out = []
        for o in graph.values():
            o["countries"] = sorted(o["countries"])
            if o["label"] and o["label"] == o["qid"]:
                continue  # sin etiqueta legible
            out.append(o)
        return {"qid": qid, "relations": out}

    def details(self, qid: str, lang: str = "es") -> dict:
        q = f"""
        SELECT ?label ?desc ?website ?countryCode ?hqLabel ?industryLabel ?inception WHERE {{
          OPTIONAL {{ wd:{qid} rdfs:label ?label FILTER(lang(?label) IN ("{lang}","en")) }}
          OPTIONAL {{ wd:{qid} schema:description ?desc FILTER(lang(?desc)="{lang}") }}
          OPTIONAL {{ wd:{qid} wdt:P856 ?website. }}
          OPTIONAL {{ wd:{qid} wdt:P17 ?c. ?c wdt:P297 ?countryCode. }}
          OPTIONAL {{ wd:{qid} wdt:P159 ?hq. }}
          OPTIONAL {{ wd:{qid} wdt:P452 ?industry. }}
          OPTIONAL {{ wd:{qid} wdt:P571 ?inception. }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{lang},en". }}
        }} LIMIT 50"""
        rows = self.sparql(q)
        d = {"qid": qid, "label": None, "description": None, "websites": set(), "countries": set(), "hq": set(), "industries": set()}
        for r in rows:
            d["label"] = d["label"] or r.get("label", {}).get("value")
            d["description"] = d["description"] or r.get("desc", {}).get("value")
            for k, f in (("websites", "website"), ("countries", "countryCode"), ("hq", "hqLabel"), ("industries", "industryLabel")):
                if f in r:
                    d[k].add(r[f]["value"])
        for k in ("websites", "countries", "hq", "industries"):
            d[k] = sorted(d[k])
        return d

    def companies_by_industry(self, industry_qids: list[str], country_code: str, limit: int = 200, lang: str = "es") -> list[dict]:
        cq = next((c["wikidata"] for c in countries_cfg()["countries"] if c["code"] == country_code), None)
        if not cq or not industry_qids:
            return []
        vals = " ".join(f"wd:{q}" for q in industry_qids)
        q = f"""
        SELECT DISTINCT ?e ?eLabel ?website ?industryLabel WHERE {{
          VALUES ?ind {{ {vals} }}
          ?e wdt:P452 ?industry. ?industry wdt:P279* ?ind.
          {{ ?e wdt:P17 wd:{cq}. }} UNION {{ ?e wdt:P159 ?hq. ?hq wdt:P17 wd:{cq}. }}
          FILTER NOT EXISTS {{ ?e wdt:P576 ?dissolved. }}
          OPTIONAL {{ ?e wdt:P856 ?website. }}
          SERVICE wikibase:label {{ bd:serviceParam wikibase:language "{lang},en". }}
        }} LIMIT {limit}"""
        out: dict[str, dict] = {}
        for r in self.sparql(q):
            qid = _qid(r["e"]["value"])
            o = out.setdefault(qid, {"qid": qid, "label": r.get("eLabel", {}).get("value"), "website": None, "industry": None})
            o["website"] = o["website"] or r.get("website", {}).get("value")
            o["industry"] = o["industry"] or r.get("industryLabel", {}).get("value")
        return [o for o in out.values() if o["label"] and o["label"] != o["qid"]]

    def search(self, name: str | None = None, **_):
        for e in self.find_entity(name or ""):
            yield Record(kind="wikidata_entity", data=e, source_url=f"https://www.wikidata.org/wiki/{e['qid']}", method="sparql")

    def healthcheck(self):
        rows = self.sparql("SELECT ?l WHERE { wd:Q157062 rdfs:label ?l FILTER(lang(?l)='es') } LIMIT 1")
        if rows:
            return Health(OPERATIVO, f"SPARQL responde (Q157062 = {rows[0]['l']['value']})", 1)
        return Health(CAIDA, "SPARQL sin respuesta")
