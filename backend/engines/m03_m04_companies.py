"""M03 Company Finder, M04 Corporate Mapping, M02 Web Discovery, M06 Contact Finder.

Cada función devuelve estadísticas reales (cuántos registros, cuántos nuevos,
cuántos descartados y por qué) para mostrarlas como progreso de la búsqueda.
"""
from __future__ import annotations

import re
from datetime import timedelta
from urllib.parse import urlsplit

from backend.adapters.base import adapter_for, run_adapter, source_available
from backend.db import session_scope
from backend.engines.m05_decision import extract_people, match_role
from backend.engines.m07_validator import validate_email_address
from backend.models import Brand, Company, CompanyRelationship, ContactChannel, Person, Source, utcnow
from backend.services.catalog import country_by_code, industries_cfg
from backend.services.ingest import add_evidence, audit, upsert_company, upsert_contact, upsert_person
from backend.services.text import canonical_domain, contains_term, norm_text, normalize_company_name, truncate

SOCIAL_OR_DIRECTORY = re.compile(r"(linkedin|facebook|instagram|twitter|x\.com|youtube|wikipedia|wikidata|tiktok|"
                                 r"glassdoor|indeed|computrabajo|bumeran|zonajobs|paginasamarillas|cylex|infobel|"
                                 r"dateas|cuitonline|opencorporates|bloomberg|crunchbase|dnb\.com|emis)\.", re.I)


# ----------------------------------------------------------------------------- M03
def size_from_activities(data: dict) -> str | None:
    t = (data.get("company_type") or "").upper()
    if "COOPERATIVA" in t:
        return "cooperativa"
    return None


def find_companies_ar_rns(industry: str, job_id: int | None, limit: int = 3000) -> dict:
    """Granos AR: sociedades con actividad CLAE activa del sector. Prioriza actividad PRINCIPAL
    del rubro y tipos societarios con escala (SA, cooperativas)."""
    recs = run_adapter("ar_rns", "search", job_id=job_id, step=f"rns:{industry}", industry=industry, limit=limit)
    stats = {"fuente": "ar_rns", "registros": len(recs), "nuevas": 0, "descartadas": 0, "motivos": {}}
    ind = industries_cfg().get(industry, {})
    with session_scope() as db:
        for r in recs:
            d = r.data
            primary_hit = any(a["primary"] and a["active"] and a["code"] in d["matched_clae"] for a in d["activities"])
            ctype = (d.get("company_type") or "").upper()
            # Descartar sociedades sin escala probable (SRL/SAS sin actividad principal del rubro)
            if not primary_hit and not ("ANONIMA" in ctype or "COOPERATIVA" in ctype):
                stats["descartadas"] += 1
                stats["motivos"]["actividad_secundaria_sin_escala"] = stats["motivos"].get("actividad_secundaria_sin_escala", 0) + 1
                continue
            payload = dict(d, industry=ind.get("name"), size=size_from_activities(d),
                           activities=[a for a in d["activities"] if a["active"]][:12])
            c, created = upsert_company(db, payload, source_key="ar_rns", source_url=r.source_url, method="descarga",
                                        published_at=r.published_at, excerpt=r.excerpt, confidence=55)
            c.activity_status = "registrada_rns"  # existencia registral; no prueba actividad comercial actual
            stats["nuevas"] += int(created)
    return stats


def find_companies_wikidata(industry: str, countries: list[str], job_id: int | None) -> dict:
    stats = {"fuente": "wikidata", "registros": 0, "nuevas": 0}
    ind = industries_cfg().get(industry, {})
    qids = ind.get("wikidata", [])
    ok, why = source_available("wikidata")
    if not ok or not qids:
        stats["omitido"] = why if not ok else "industria sin QIDs configurados"
        return stats
    wd = adapter_for("wikidata")
    for cc in countries:
        try:
            rows = wd.companies_by_industry(qids, cc)
        except Exception as e:
            stats.setdefault("errores", []).append(f"{cc}: {e}")
            continue
        stats["registros"] += len(rows)
        with session_scope() as db:
            for r in rows:
                c, created = upsert_company(db, {"name": r["label"], "country": cc, "wikidata_id": r["qid"],
                                                 "website": r.get("website"), "industry": ind.get("name"),
                                                 "secondary_industries": [r["industry"]] if r.get("industry") else []},
                                            source_key="wikidata", source_url=f"https://www.wikidata.org/wiki/{r['qid']}",
                                            method="sparql", excerpt=f"{r['label']} — industria {r.get('industry')}", confidence=50)
                stats["nuevas"] += int(created)
    return stats


def discover_sector_sources(industry: str, job_id: int | None) -> dict:
    """Lee las fuentes prioritarias del rubro (p.ej. entidades de la BCR) y registra
    cámaras/asociaciones como FUENTES CANDIDATAS que requieren aprobación."""
    ind = industries_cfg().get(industry, {})
    stats = {"fuentes_leidas": 0, "entidades": 0, "fuentes_nuevas": 0, "entidades_listadas": []}
    for key in ind.get("priority_sources", []):
        if key == "ar_rns":
            continue
        recs = run_adapter(key, "search", job_id=job_id, step=f"fuente_sectorial:{key}")
        if not recs:
            continue
        stats["fuentes_leidas"] += 1
        with session_scope() as db:
            for r in recs:
                name = r.data["name"]
                stats["entidades"] += 1
                stats["entidades_listadas"].append(name)
                skey = "disc_" + re.sub(r"[^a-z0-9]+", "_", norm_text(name))[:60]
                if not db.query(Source).filter_by(key=skey).first():
                    db.add(Source(key=skey, name=name, url=r.data.get("href") or "", category="camara",
                                  countries=r.data.get("countries", []), industries=[industry], access_type="html",
                                  automation_permission="no_verificado", status="pendiente_autorizacion", enabled=False,
                                  discovered=True, notes=f"Descubierta en {r.data.get('listed_by')} ({r.source_url}). Requiere aprobación antes de automatizar."))
                    stats["fuentes_nuevas"] += 1
    return stats


# ----------------------------------------------------------------------------- M02 (SearXNG)
def web_discovery(plan: dict, job_id: int | None, max_queries: int = 12) -> dict:
    stats = {"consultas": 0, "resultados": 0, "dominios_candidatos": 0, "estado": None}
    ok, why = source_available("searxng_local")
    if not ok:
        stats["estado"] = why
        return stats
    results = []
    for q in plan["queries"][:max_queries]:
        lang = "es" if any(ch in q["q"] for ch in "áéíóúñ") or plan["languages"][0] == "es" else "en"
        recs = run_adapter("searxng_local", "search", job_id=job_id, step=f"searxng:{q['type']}", query=q["q"], language=lang)
        stats["consultas"] += 1
        for r in recs:
            results.append(dict(r.data, qtype=q["type"]))
        if not recs:
            # Si SearXNG no está configurado, no insistir con el resto de consultas
            ok, why = source_available("searxng_local")
            if not ok:
                stats["estado"] = why
                break
    stats["resultados"] = len(results)
    stats["items"] = results[:200]
    return stats


# ----------------------------------------------------------------------------- M04
def map_corporate(entity: str, country: str | None, job_id: int | None) -> dict:
    """Grupo global -> entidad local -> marcas. Wikidata como fuente abierta (puede estar
    desactualizada): todas las relaciones quedan 'publicado en fuente abierta' y las marcas
    'pendiente de verificación vigente' hasta tener evidencia local actual."""
    stats = {"entidad": entity, "grupo": None, "entidad_local": None, "subsidiarias": 0, "marcas": 0,
             "descartadas_brasil": 0, "historicas": 0}
    ok, why = source_available("wikidata")
    if not ok:
        stats["omitido"] = why
        return stats
    wd = adapter_for("wikidata")
    try:
        cands = wd.find_entity(entity)
    except Exception as e:
        stats["error"] = str(e)
        return stats
    if not cands:
        return stats
    # El grupo: el candidato cuyo nombre coincide más exactamente
    ne = norm_text(entity)
    cands.sort(key=lambda c: (norm_text(c["label"] or "") != ne, len(c["label"] or "")))
    group = cands[0]
    cname = (country_by_code(country) or {}).get("name") if country else None
    local = None
    if cname:
        for c in cands:
            lab = norm_text(c["label"] or "")
            if norm_text(cname) in lab or any(norm_text(cname) in norm_text(x) for x in c["countries"]):
                local = c
                break
    try:
        det = wd.details(group["qid"])
        graph = wd.corporate_graph(group["qid"])
    except Exception as e:
        stats["error"] = str(e)
        return stats
    with session_scope() as db:
        g, _ = upsert_company(db, {"name": det.get("label") or group["label"], "country": None, "wikidata_id": group["qid"],
                                   "website": (det.get("websites") or [None])[0], "entity_type": "grupo",
                                   "description": det.get("description"), "industry": (det.get("industries") or [None])[0]},
                              source_key="wikidata", source_url=f"https://www.wikidata.org/wiki/{group['qid']}", method="sparql",
                              excerpt=f"{det.get('label')}: {det.get('description')}; sede {det.get('hq')}", confidence=60)
        g.entity_type = "grupo"
        stats["grupo"] = {"id": g.id, "name": g.name, "qid": group["qid"], "website": g.website, "hq": det.get("hq")}
        if country:
            lname = (local["label"] if local else f"{g.name} {cname}")
            lc, created = upsert_company(db, {"name": lname, "country": country, "wikidata_id": local["qid"] if local else None,
                                              "entity_type": "subsidiaria", "industry": g.industry,
                                              "website": (local["websites"] or [None])[0] if local else None},
                                         source_key="wikidata" if local else "inferencia",
                                         source_url=f"https://www.wikidata.org/wiki/{local['qid']}" if local else None,
                                         method="sparql" if local else "regla",
                                         excerpt=("Entidad local en Wikidata" if local else
                                                  f"Operación local supuesta de {g.name} en {cname}: PENDIENTE de confirmar razón social con fuente oficial"),
                                         confidence=50 if local else 20)
            lc.entity_type = "subsidiaria"
            if not local:
                lc.review_status = "pendiente"
                lc.extra = dict(lc.extra or {}, nota="Entidad local no confirmada: falta razón social oficial (RFC/CUIT/NIT).")
            _relate(db, g.id, lc.id, "subsidiaria", "publicado" if local else "inferido_pendiente")
            stats["entidad_local"] = {"id": lc.id, "name": lc.name, "confirmada": bool(local)}
        for r in graph["relations"]:
            if "BR" in r["countries"] and not any(c != "BR" for c in r["countries"]):
                stats["descartadas_brasil"] += 1
                continue
            historical = bool(r.get("dissolved") or r.get("ended"))
            if r["relation"] == "marca":
                b = db.query(Brand).filter_by(company_id=g.id, name=r["label"], country=None).first()
                if not b:
                    b = Brand(company_id=g.id, name=r["label"], wikidata_id=r["qid"], country=None)
                    db.add(b)
                    db.flush()
                b.status = "historica" if historical else "pendiente_verificacion"
                add_evidence(db, "brand", b.id, "marca_de", g.name, source_url=f"https://www.wikidata.org/wiki/{r['qid']}",
                             source_key="wikidata", method="sparql", excerpt=f"{r['label']} — marca de {g.name} según Wikidata",
                             status="publicado", confidence=40)
                stats["marcas"] += 1
            elif r["relation"] in ("subsidiaria", "matriz", "propietario"):
                covered = [c for c in r["countries"] if c != "BR" and country_by_code(c) is not None]
                if r["countries"] and not covered and r["relation"] == "subsidiaria":
                    # Subsidiaria de otro mercado (p. ej. Unilever UK): fuera del alcance LATAM.
                    stats["fuera_de_cobertura"] = stats.get("fuera_de_cobertura", 0) + 1
                    continue
                cc = covered[0] if covered else None
                sc, _ = upsert_company(db, {"name": r["label"], "country": cc, "wikidata_id": r["qid"], "website": r.get("website"),
                                            "entity_type": "subsidiaria" if r["relation"] == "subsidiaria" else "grupo"},
                                       source_key="wikidata", source_url=f"https://www.wikidata.org/wiki/{r['qid']}", method="sparql",
                                       excerpt=f"{r['label']} — {r['relation']} de {g.name} (Wikidata)", confidence=40)
                if historical:
                    sc.activity_status = "historica"
                    stats["historicas"] += 1
                if r["relation"] == "subsidiaria":
                    _relate(db, g.id, sc.id, "subsidiaria", "historico" if historical else "publicado")
                    stats["subsidiarias"] += 1
                else:
                    _relate(db, sc.id, g.id, r["relation"], "publicado")
    return stats


def _relate(db, parent_id: int, child_id: int, relation: str, status: str):
    if parent_id == child_id:
        return
    rel = db.query(CompanyRelationship).filter_by(parent_id=parent_id, child_id=child_id, relation=relation).first()
    if not rel:
        db.add(CompanyRelationship(parent_id=parent_id, child_id=child_id, relation=relation, status=status))
    else:
        rel.status = status


# ----------------------------------------------------------------------------- M06 + M05 sobre sitio oficial
CONTACT_PATHS = ["/contacto", "/contact", "/contactenos", "/nosotros", "/quienes-somos", "/about", "/prensa",
                 "/proveedores", "/suppliers", "/equipo", "/team"]


def crawl_company_site(company_id: int, job_id: int | None, max_pages: int = 8, use_llm: bool = True) -> dict:
    """Visita la home del dominio oficial y hasta `max_pages` páginas relevantes enlazadas
    (contacto, equipo, prensa, proveedores). Sin recursión. Respeta robots.txt."""
    stats = {"paginas": 0, "contactos": 0, "personas": 0, "errores": [], "bloqueado": None}
    with session_scope() as db:
        c = db.get(Company, company_id)
        if not c or not c.domain:
            stats["errores"].append("sin dominio oficial")
            return stats
        domain, website, cname, country = c.domain, c.website or f"https://{c.domain}", c.name, c.country
    ex = adapter_for("web_extractor")
    from backend.services.http import FetchError, RobotsDisallowed, SourceBlocked
    queue, seen = [website], set()
    while queue and stats["paginas"] < max_pages:
        url = queue.pop(0)
        if url in seen:
            continue
        seen.add(url)
        try:
            page = ex.fetch(url, official_domain=domain)
        except RobotsDisallowed as e:
            stats["bloqueado"] = f"robots.txt: {e}"
            break
        except SourceBlocked as e:
            stats["bloqueado"] = f"{e} (no se evade)"
            break
        except (FetchError, Exception) as e:
            stats["errores"].append(f"{url}: {truncate(str(e), 120)}")
            continue
        stats["paginas"] += 1
        if stats["paginas"] == 1:
            for l in page.get("links", []):
                if l not in queue:
                    queue.append(l)
        with session_scope() as db:
            for ct in page.get("contacts", []):
                if ct["kind"] == "email" and not ct.get("same_domain"):
                    continue  # correos de otros dominios (agencias, webmail) no se asignan a la empresa
                v = validate_email_address(ct["value"], corporate_domain=domain, published_by_company=True) if ct["kind"] == "email" else None
                if v and v["status"] == "invalido":
                    continue
                if ct["kind"] == "email" and ct.get("scope") == "personal_profesional":
                    # Correo nominativo publicado en el sitio: se guarda como canal de la empresa
                    # (no se asocia a una persona salvo que la página la vincule explícitamente).
                    pass
                cc, created = upsert_contact(db, kind=ct["kind"], value=ct["value"], company_id=company_id,
                                             scope=ct.get("scope", "institucional"), area=ct.get("area"), source_url=url,
                                             source_key="web_extractor", status=(v or {}).get("status", "publicado_por_empresa"),
                                             method="html", excerpt=ct.get("context"))
                if cc and v:
                    cc.verification_detail = v["detail"]
                stats["contactos"] += int(created)
            people = extract_people(page.get("text", ""), page.get("jsonld_persons"), company_hint=cname, use_llm=use_llm)
            for p in people:
                r = p["role"]
                person, created = upsert_person(db, {"full_name": p["full_name"], "title_raw": p["title_raw"],
                                                     "title_normalized": r["canonical"], "area": r["area"],
                                                     "decision_level": r["level"], "decision_score": r["weight"] * 5,
                                                     "company_id": company_id, "country": country,
                                                     "regional_scope": "regional" if r.get("regional") else None,
                                                     "profile_url": p.get("profile_url")},
                                                source_key="web_extractor", source_url=url, method=p["method"],
                                                published_at=page.get("meta", {}).get("published_at"), excerpt=p["excerpt"], confidence=65)
                if person:
                    for ev in []:
                        pass
                    stats["personas"] += int(created)
    with session_scope() as db:
        c = db.get(Company, company_id)
        c.last_checked_at = utcnow()
        if stats["paginas"]:
            c.domain_status = "sitio_accesible"
        elif stats["bloqueado"]:
            c.domain_status = "sitio_restringido"
    return stats


def find_people_in_news(company_id: int, company_name: str, country: str | None, job_id: int | None) -> dict:
    """Nombramientos y entrevistas en señales ya capturadas (GDELT/RSS) de esa empresa.
    Se extraen personas solo de títulos/bajadas guardados (no se descargan artículos con paywall)."""
    from backend.models import BusinessSignal
    stats = {"notas": 0, "personas": 0}
    with session_scope() as db:
        sigs = db.query(BusinessSignal).filter(BusinessSignal.company_id == company_id).limit(200).all()
        for s in sigs:
            text = f"{s.title}. {s.summary or ''}"
            stats["notas"] += 1
            for p in extract_people(text, company_hint=company_name, use_llm=False):
                r = p["role"]
                person, created = upsert_person(db, {"full_name": p["full_name"], "title_raw": p["title_raw"],
                                                     "title_normalized": r["canonical"], "area": r["area"], "decision_level": r["level"],
                                                     "decision_score": r["weight"] * 5, "company_id": company_id, "country": country},
                                                source_key=s.source_key, source_url=s.url, method="regla",
                                                published_at=s.published_at, excerpt=p["excerpt"], confidence=45)
                stats["personas"] += int(created)
    return stats


# ----------------------------------------------------------------------------- M03: dominio oficial vía Wikidata
def _core_name(name: str) -> str:
    """Nombre sin forma societaria ni sufijos (S.A., SAIC, Sociedad Anónima Agrícola...)."""
    n = normalize_company_name(name or "")
    n = re.split(r"\bsociedad anonima\b|\bsociedad de responsabilidad\b|\bs\s?a\b|\bsaic\b|\bsrl\b|\bs\s?r\s?l\b|\bcoop\b", n)[0]
    n = re.sub(r"\bhnos\b", "hermanos", n)
    n = re.sub(r"\(.*?\)", "", n)
    return re.sub(r"\s+", " ", n).strip()


def _assign_domain(cid: int, qid: str, label: str, url: str, countries: list[str]) -> bool:
    dom = canonical_domain(url)
    if not dom or SOCIAL_OR_DIRECTORY.search(dom):
        return False
    with session_scope() as db:
        comp = db.get(Company, cid)
        if comp.domain:
            return False
        comp.domain, comp.website, comp.domain_status = dom, url, "publicado_wikidata"
        comp.wikidata_id = comp.wikidata_id or qid
        add_evidence(db, "company", cid, "website", url, source_url=f"https://www.wikidata.org/wiki/{qid}",
                     source_key="wikidata", method="sparql",
                     excerpt=f"{label} ({', '.join(countries)}) — sitio oficial P856: {url}", status="publicado", confidence=60)
    return True


def resolve_domains_wikidata(industry: str, country: str, job_id: int | None, limit: int = 40) -> dict:
    """Las empresas del RNS no traen sitio web. Se cruza con Wikidata en dos pasos:
    1) una sola consulta de empresas del rubro en el país con sitio oficial (P856), emparejadas
       localmente por nombre casi exacto; 2) búsquedas puntuales para las restantes (hasta `limit`).
    Solo se asigna el dominio si nombre y país coinciden y hay un único sitio. Si hay dudas, nada."""
    from rapidfuzz import fuzz
    stats = {"consultadas": 0, "dominios": 0, "ambiguas": 0}
    ok, why = source_available("wikidata")
    if not ok:
        stats["estado"] = why
        return stats
    ind = industries_cfg().get(industry, {})
    industry_name = ind.get("name", industry)
    cname = norm_text((country_by_code(country) or {}).get("name") or "")
    with session_scope() as db:
        rows = (db.query(Company.id, Company.name)
                .filter(Company.country == country, Company.industry == industry_name, Company.domain.is_(None),
                        Company.review_status != "descartada").all())
    by_core: dict[str, list[int]] = {}
    for cid, name in rows:
        by_core.setdefault(_core_name(name), []).append(cid)
    wd = adapter_for("wikidata")
    # Paso 1: cruce masivo
    try:
        listed = wd.companies_by_industry(ind.get("wikidata") or [], country, 400) if ind.get("wikidata") else []
    except Exception as e:
        listed, stats["estado"] = [], f"{type(e).__name__}: {e}"
    done: set[int] = set()
    for o in listed:
        if not o.get("website"):
            continue
        core = _core_name(o.get("label") or "")
        if len(core) < 4:
            continue
        hits = [k for k in by_core if fuzz.ratio(k, core) >= 94]
        ids = [i for k in hits for i in by_core[k]]
        if len(ids) != 1:
            stats["ambiguas"] += 1 if ids else 0
            continue
        if _assign_domain(ids[0], o["qid"], o.get("label"), o["website"], [cname]):
            stats["dominios"] += 1
            done.add(ids[0])
    # Paso 2: búsquedas puntuales para las de mayor potencial
    for cid, name in rows[: limit * 3]:
        if stats["consultadas"] >= limit:
            break
        if cid in done:
            continue
        target = _core_name(name)
        if len(target) < 4:
            continue
        stats["consultadas"] += 1
        try:
            cands = wd.find_entity(target)
        except Exception as e:  # cuota, red, respuesta malformada: se corta sin inventar nada
            stats["estado"] = f"{type(e).__name__}: {e}"
            break
        good = [c for c in cands if fuzz.ratio(_core_name(c.get("label") or ""), target) >= 94
                and any(norm_text(x) == cname for x in c["countries"]) and len(c["websites"]) == 1]
        if len(good) != 1:
            stats["ambiguas"] += 1 if len(good) > 1 else 0
            continue
        if _assign_domain(cid, good[0]["qid"], good[0].get("label"), good[0]["websites"][0], good[0]["countries"]):
            stats["dominios"] += 1
    return stats
