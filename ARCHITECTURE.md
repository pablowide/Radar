# Arquitectura

```
Navegador (React + TS + Tailwind, servido por FastAPI)
      │  cookie HttpOnly (JWT), solo 127.0.0.1
FastAPI (backend/api) ── exportaciones CSV/XLSX
      │
Cola persistente (search_jobs) ── Worker (hilo) ── Scheduler M12 (tick 1 min, refresh_schedules)
      │
Motores (backend/engines)  ──  Adaptadores de fuentes (backend/adapters)  ──  PoliteClient HTTP
      │                                                                          robots.txt, intervalos por dominio,
Ingesta M11 (dedupe, evidencia, auditoría, exclusiones)                          caché ETag, 429/403 → pausa, SSRF guard
      │
SQLite (WAL, FTS5, migraciones Alembic)            Ollama local opcional (JSON Schema) → si falla, reglas
```

## Motores

| Motor | Módulo | Función |
|---|---|---|
| M01 Query Understanding | `engines/m01_query.py` | Detecta modo (empresa/industria/libre), países, industria; expande términos ES/EN; arma consultas. LLM opcional, nunca obligatorio. |
| M02 Web Discovery | `engines/m03_m04_companies.py::web_discovery` | SearXNG local. Descarta redes sociales y directorios como "sitio oficial". |
| M03 Company Finder | `find_companies_ar_rns`, `find_companies_wikidata`, `discover_sector_sources`, `resolve_domains_wikidata` | Registro Nacional de Sociedades (AR) por CLAE, Wikidata por industria y país, cámaras sectoriales, cruce de dominio oficial con Wikidata (P856) solo si nombre y país coinciden. |
| M04 Corporate Mapping | `map_corporate` | Grupo, entidad local, subsidiarias, marcas (P749/P127/P355/P1716). Marcas siempre "pendiente de verificación"; históricas marcadas; Brasil y otros mercados fuera de alcance se descartan. |
| M05 Decision Maker | `engines/m05_decision.py` | Reglas (regex por rol y nivel, `config/roles`), JSON-LD `Person`, LLM opcional con verificación anti-alucinación (nombre y fragmento deben existir en el texto). |
| M06 Contact Finder | `crawl_company_site`, `adapters/web/extract.py` | Home + hasta 8 páginas (contacto, equipo, prensa, proveedores). Solo canales publicados; nunca se arma un email. Celulares descartados. |
| M07 Validator | `engines/m07_validator.py` | Sintaxis y MX (sin sondeo SMTP), estados de verificación, Confidence Score 20/25/15/20/20. |
| M08 Tender Radar | `engines/m08_m10_radar.py::run_tenders` | SECOP II, OCDS (GT, HN, EC, DO, UY, PE, PY, Mendoza, CL, Nuevo León), Banco Mundial, COMPR.AR. Clasificación por UNSPSC y diccionario de servicios. |
| M09 Pitch Radar | `run_media`, `run_gdelt_pitches` | Medios del sector (RSS/sitemaps) y GDELT. Una nota de "cuenta en revisión" crea una oportunidad de concurso privado. |
| M10 Signal Radar | `process_news`, `run_company_signals` | Señales tipificadas con evidencia. Filtro estricto: empresa conocida, pitch o señal fuerte. |
| M11 Ingest/Dedupe | `services/ingest.py` | ID público → QID → dominio+país → nombre normalizado → alias → RapidFuzz ≥93 en el mismo país. Evidencia y auditoría por cada cambio. Lista de exclusión. |
| M12 Scheduler | `scheduler/` | Frecuencias: licitaciones 6 h, concursos 12 h, noticias 24 h, directivos 7 d, descubrimiento 15 d, contactos 30/60 d, validación de fuentes 7 d, backup 24 h. Registra períodos sin conexión. |

## Cola persistente

Cada búsqueda es un `search_job`. Cada paso (`Ctx.step`) guarda su resultado; si el proceso se corta, al iniciar
`recover_interrupted()` lo devuelve a pendiente y los pasos ya hechos no se repiten. `dedupe_key` evita trabajos duplicados.
Se puede pausar, cancelar y reanudar. Reintentos limitados con espera exponencial.

## Adaptadores

`adapters/base.py`: `SourceAdapter` (discover/search/fetch/normalize/validate/healthcheck/refresh), registro `@register`, cuotas por período.
`run_adapter()` nunca lanza: ante 429/403/CAPTCHA pausa la fuente respetando `Retry-After`; ante cuota agotada la pausa hasta la
renovación; ante falta de credencial la marca *pendiente de configuración*; ante robots.txt restrictivo la deja en consulta manual.
Cada ejecución queda en `job_runs`. Las fuentes se declaran en `config/sources/*.yaml`.

## Datos

28 tablas (`backend/models/entities.py`): países, industrias, empresas, alias, relaciones, marcas, personas, historial laboral,
canales de contacto, evidencia, fuentes, oportunidades y documentos, señales, búsquedas y trabajos, ejecuciones, programaciones,
cuotas, caché HTTP, lead scores, CRM y actividades, exclusiones, usuarios, auditoría, ajustes. FTS5 sobre empresas y oportunidades.

## Puntajes

- **Confidence Score** (personas y contactos): identidad 20, cargo 25, empresa y país 15, canal 20, actualidad 20.
- **Lead Score** (empresas): ajuste ICP 30, señales 20, oportunidades 20, decisores 15, contactabilidad 10, actividad 5. Pesos e ICP editables en Ajustes.
