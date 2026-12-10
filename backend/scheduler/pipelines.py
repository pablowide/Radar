"""Handlers de trabajos: búsqueda (rápida/profunda), refrescos programados, backups y healthchecks."""
from __future__ import annotations

from datetime import timedelta

from backend.adapters.base import ADAPTERS, adapter_for, load_all, record_run
from backend.db import session_scope
from backend.services.catalog import resolve_countries
from backend.engines import scoring
from backend.engines.m01_query import SearchParams, build_plan
from backend.engines.m03_m04_companies import (crawl_company_site, resolve_domains_wikidata, discover_sector_sources, find_companies_ar_rns,
                                               find_companies_wikidata, find_people_in_news, map_corporate, web_discovery)
from backend.engines.m08_m10_radar import run_company_signals, run_gdelt_pitches, run_media, run_tenders
from backend.models import Company, Person, RefreshSchedule, SearchJob, SearchQuery, Setting, Source, SourceAdapter as SA, utcnow
from backend.scheduler.jobs import Ctx, enqueue, handler
from backend.services.catalog import sources_cfg
from backend.services.text import norm_text


@handler("search")
def search_job(ctx: Ctx, payload: dict):
    load_all()
    params = SearchParams(**payload.get("params", {}))
    plan = ctx.step("plan", build_plan, params)
    with session_scope() as db:
        j = db.get(SearchJob, ctx.job_id)
        if j.query_id:
            q = db.get(SearchQuery, j.query_id)
            q.plan = plan
    ctx.note(consultas_generadas=len(plan["queries"]), fuentes_pendientes=[])
    deep = params.depth in ("profundo", "continuo")
    countries = plan["countries"]

    if plan["mode"] == "industria":
        ind = plan["industry"]
        if "AR" in countries and ind in ("granos", "consumo_masivo"):
            r = ctx.step("m03_rns", find_companies_ar_rns, ind, ctx.job_id, 3000 if deep else 800)
            ctx.note(fuentes_consultadas=1, empresas_nuevas=r.get("nuevas", 0), empresas_descartadas=r.get("descartadas", 0))
        r = ctx.step("m03_sector_sources", discover_sector_sources, ind, ctx.job_id)
        ctx.note(fuentes_consultadas=r.get("fuentes_leidas", 0), fuentes_descubiertas=r.get("fuentes_nuevas", 0))
        r = ctx.step("m03_wikidata", find_companies_wikidata, ind, countries[:6], ctx.job_id)
        ctx.note(fuentes_consultadas=1, empresas_nuevas=r.get("nuevas", 0))
        for cc in [c for c in countries if c in ("AR", "MX", "CO", "CL", "PE")][:3]:
            r = ctx.step(f"m03_domains:{cc}", resolve_domains_wikidata, ind, cc, ctx.job_id, 40 if deep else 15)
            ctx.note(dominios_resueltos=r.get("dominios", 0))
        if "MX" in countries:
            ctx.note(fuentes_pendientes=["DENUE (México): requiere token gratuito"] if not adapter_for("mx_denue").settings.inegi_denue_token else [])
    elif plan["mode"] == "empresa":
        country = countries[0] if len(countries) == 1 else None
        r = ctx.step("m04_corporate", map_corporate, plan["entity"], country, ctx.job_id)
        ctx.note(fuentes_consultadas=1, empresas_nuevas=r.get("subsidiarias", 0), marcas=r.get("marcas", 0))
        local = (r or {}).get("entidad_local") or {}
        group = (r or {}).get("grupo") or {}
        target_id = local.get("id") or group.get("id")
        if target_id:
            r2 = ctx.step("m10_company_signals", run_company_signals, plan["entity"], target_id, country, ctx.job_id)
            ctx.note(fuentes_consultadas=1, senales=r2.get("senales", 0))
            r3 = ctx.step("m05_people_news", find_people_in_news, target_id, plan["entity"], country, ctx.job_id)
            ctx.note(decisores_encontrados=r3.get("personas", 0))

    elif plan["mode"] == "oportunidades":
        # Licitaciones de las fuentes que cubren los países pedidos + concursos privados en medios.
        from backend.adapters.procurement.ocds import DEFAULT_PUBLICATIONS
        by_country = {"CO": ["co_secop2"], "AR": ["ar_comprar"], "CL": ["cl_mercadopublico"], "MX": ["mx_comprasmx"]}
        srcs = ["intl_worldbank"] + [s for c in countries for s in by_country.get(c, [])]
        for src in dict.fromkeys(srcs):
            r = ctx.step(f"m08:{src}", run_tenders, ctx.job_id, None, [src])
            ctx.note(fuentes_consultadas=1, oportunidades_detectadas=sum(v.get("relevantes", 0) for v in (r or {}).values()))
        for pid, (cc, _label) in DEFAULT_PUBLICATIONS.items():
            if cc in countries and _ocds_due(pid):
                r = ctx.step(f"m08:ocds:{pid}", _ocds_step, ctx.job_id, None, pid)
                ctx.note(fuentes_consultadas=1, oportunidades_detectadas=sum(v.get("relevantes", 0) for v in (r or {}).values()))
        r = ctx.step("m09_media", run_media, ctx.job_id, None)
        ctx.note(fuentes_consultadas=len(r or {}), oportunidades_detectadas=sum(v.get("pitches", 0) for v in (r or {}).values()))
        pend = []
        if "MX" in countries:
            pend.append("Compras MX: el portal federal exige captcha; solo consulta manual (se muestra el enlace)")
        if "CL" in countries and not get_settings().mercadopublico_ticket:
            pend.append("Mercado Público (Chile): falta ticket gratuito; se usan los datos OCDS de ChileCompra")
        ctx.note(fuentes_pendientes=pend)

    r = ctx.step("m02_searxng", web_discovery, plan, ctx.job_id, 20 if deep else 8)
    ctx.note(consultas_ejecutadas=r.get("consultas", 0))
    if r.get("estado"):
        ctx.note(fuentes_pendientes=[f"SearXNG: {r['estado']}"])

    if deep and plan["mode"] in ("empresa", "industria"):
        # Sitios oficiales de las empresas con dominio (las de mayor potencial primero)
        with session_scope() as db:
            q = db.query(Company.id).filter(Company.domain.isnot(None), Company.review_status != "descartada")
            if plan["mode"] == "empresa":
                # Solo las entidades del grupo en los países pedidos (no unilever.de, unilever.nl...)
                q = q.filter(Company.name.ilike(f"%{plan['entity']}%"), Company.country.in_(countries))
            if countries and plan["mode"] == "industria":
                q = q.filter(Company.country.in_(countries), Company.industry == plan["industry_name"])
            ids = [i for (i,) in q.order_by(Company.commercial_potential.desc()).limit(15)]
        for cid in ids:
            r = ctx.step(f"m06_site:{cid}", crawl_company_site, cid, ctx.job_id)
            ctx.note(contactos_identificados=r.get("contactos", 0), decisores_encontrados=r.get("personas", 0),
                     errores=len(r.get("errores", [])))

    if plan["mode"] != "empresa" or deep:
        r = ctx.step("m09_pitches", run_gdelt_pitches, ctx.job_id, countries[:5], "14d")
        ctx.note(oportunidades_detectadas=r.get("pitches", 0))
    ctx.step("scoring", lambda: scoring.recompute_all(5000))


# ----------------------------------------------------------------------------- refrescos M12
DEFAULT_SCHEDULES = [
    ("licitaciones", "Licitaciones abiertas", 6),
    ("concursos_privados", "Concursos privados (medios)", 12),
    ("noticias", "Noticias y señales comerciales", 24),
    ("directivos", "Cambios de directivos", 24 * 7),
    ("descubrimiento", "Descubrimiento empresarial", 24 * 15),
    ("contactos_prioritarios", "Contactos prioritarios", 24 * 30),
    ("contactos_generales", "Contactos generales", 24 * 60),
    ("validacion_fuentes", "Validación de fuentes", 24 * 7),
    ("backup", "Backup local", 24),
]


OCDS_MIN_HOURS = 20  # los archivos anuales OCDS pesan cientos de MB y se publican a diario: 1 descarga por día alcanza


def _ocds_due(pid: int) -> bool:
    from datetime import datetime
    with session_scope() as db:
        s = db.get(Setting, f"ocds_last:{pid}")
        return not s or utcnow() - datetime.fromisoformat(s.value["at"]) > timedelta(hours=OCDS_MIN_HOURS)


def _ocds_step(job_id, since, pid):
    r = run_tenders(job_id, since, ["ocds_registry"], [pid])
    with session_scope() as db:
        s = db.get(Setting, f"ocds_last:{pid}") or Setting(key=f"ocds_last:{pid}", value={})
        s.value = {"at": utcnow().isoformat()}
        db.merge(s)
    return r


@handler("refresh")
def refresh_job(ctx: Ctx, payload: dict):
    load_all()
    key = payload["schedule"]
    with session_scope() as db:
        sch = db.query(RefreshSchedule).filter_by(key=key).one()
        wm = dict(sch.watermark or {})
    from datetime import datetime
    since = datetime.fromisoformat(wm["since"]) - timedelta(hours=6) if wm.get("since") else None
    if key == "licitaciones":
        # Un paso por fuente (y por publicación OCDS): si se corta, se retoma desde la siguiente.
        from backend.adapters.procurement.ocds import DEFAULT_PUBLICATIONS
        from backend.engines.m08_m10_radar import PROCUREMENT_SOURCES
        enabled = set(resolve_countries(None))
        for src in PROCUREMENT_SOURCES:
            if src == "ocds_registry":
                for pid, (cc, _label) in DEFAULT_PUBLICATIONS.items():
                    if cc in enabled and _ocds_due(pid):
                        ctx.step(f"tenders:ocds:{pid}", _ocds_step, ctx.job_id, since, pid)
            else:
                ctx.step(f"tenders:{src}", run_tenders, ctx.job_id, since, [src])
    elif key == "concursos_privados":
        ctx.step("media", run_media, ctx.job_id, since)
    elif key == "noticias":
        ctx.step("media", run_media, ctx.job_id, since)
        ctx.step("gdelt_pitches", run_gdelt_pitches, ctx.job_id, None, "2d")
    elif key == "directivos":
        with session_scope() as db:
            comps = [(c.id, c.name, c.country) for c in db.query(Company).filter(Company.favorite.is_(True)).limit(30)]
        for cid, name, cc in comps:
            ctx.step(f"signals:{cid}", run_company_signals, name, cid, cc, ctx.job_id, "1m")
            ctx.step(f"people:{cid}", find_people_in_news, cid, name, cc, ctx.job_id)
    elif key == "descubrimiento":
        with session_scope() as db:
            saved = [(q.id, q.params) for q in db.query(SearchQuery).filter(SearchQuery.saved.is_(True))]
        for qid, params in saved:
            enqueue("search", {"params": dict(params, depth="rapido")}, dedupe_key=f"saved:{qid}", query_id=qid)
    elif key in ("contactos_prioritarios", "contactos_generales"):
        with session_scope() as db:
            q = db.query(Company.id).filter(Company.domain.isnot(None))
            q = q.filter((Company.favorite.is_(True)) | (Company.commercial_potential >= 50)) if key == "contactos_prioritarios" else q
            ids = [i for (i,) in q.order_by(Company.last_checked_at).limit(40 if key == "contactos_prioritarios" else 100)]
        for cid in ids:
            ctx.step(f"site:{cid}", crawl_company_site, cid, ctx.job_id)
    elif key == "validacion_fuentes":
        ctx.step("health", healthcheck_all)
    elif key == "backup":
        from backend.services.backup import run_backup
        ctx.step("backup", run_backup)
    if key == "licitaciones":
        ctx.step("refit", scoring.refit_opportunities)
    ctx.step("scoring", lambda: scoring.recompute_all(20000))
    with session_scope() as db:
        sch = db.query(RefreshSchedule).filter_by(key=key).one()
        sch.watermark = dict(sch.watermark or {}, since=utcnow().isoformat())
        sch.last_status = "ok"


@handler("healthcheck")
def healthcheck_job(ctx: Ctx, payload: dict):
    ctx.step("health", healthcheck_all, payload.get("keys"))


def healthcheck_all(keys: list[str] | None = None) -> dict:
    """Prueba real de cada conector con adaptador. Actualiza estado en `sources`."""
    load_all()
    from backend.adapters.base import Health
    from backend.services.http import FetchError, RobotsDisallowed, SourceBlocked
    out = {}
    cfgs = sources_cfg()
    for key, cfg in cfgs.items():
        if keys and key not in keys:
            continue
        if not cfg.get("adapter"):
            continue
        ad = adapter_for(key)
        if ad is None:
            continue
        started = utcnow()
        try:
            h = ad.healthcheck()
        except RobotsDisallowed as e:
            h = Health("acceso_restringido", f"robots.txt no permite el acceso: {e}")
        except SourceBlocked as e:
            h = Health("acceso_restringido" if e.status in (403, 451) else "cuota_agotada" if e.status == 429 else "fuente_caida",
                       f"{e}. No se evade.")
        except FetchError as e:
            h = Health("fuente_caida", str(e))
        except Exception as e:
            h = Health("fuente_caida", f"{type(e).__name__}: {e}")
        with session_scope() as db:
            s = db.query(Source).filter_by(key=key).one_or_none()
            if s:
                s.status = h.status if s.enabled else "deshabilitado"
                s.last_run_at = utcnow()
                if h.status == "operativo":
                    s.last_success_at = utcnow()
                    s.last_result_count = h.results
                    s.last_error = None
                    s.paused_until = None
                else:
                    s.last_error = h.detail
            sa = db.query(SA).filter_by(key=key).one_or_none() or SA(key=key, module=type(ad).__module__, engine=ad.engine)
            sa.health, sa.health_detail, sa.last_healthcheck_at = h.status, h.detail, utcnow()
            db.add(sa)
        record_run(key, None, "healthcheck", "ok" if h.status == "operativo" else "error", items=h.results,
                   detail=h.detail, started=started)
        out[key] = {"status": h.status, "detail": h.detail}
    return out
