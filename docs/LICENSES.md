# Licencias

Todas las dependencias son open source con licencias que permiten uso comercial interno sin costo.

## Backend (Python)
| Paquete | Licencia | | Paquete | Licencia |
|---|---|---|---|---|
| FastAPI | MIT | | Trafilatura | Apache-2.0 |
| Uvicorn | BSD-3 | | feedparser | BSD-2 |
| Pydantic / pydantic-settings | MIT | | RapidFuzz | MIT |
| SQLAlchemy / Alembic | MIT | | pypdf | BSD-3 |
| HTTPX | BSD-3 | | openpyxl | MIT |
| BeautifulSoup4 | MIT | | pandas | BSD-3 |
| lxml | BSD-3 | | dnspython | ISC |
| email-validator | Unlicense | | phonenumbers | Apache-2.0 |
| APScheduler 3 | MIT | | PyJWT | MIT |
| argon2-cffi | MIT | | PyYAML | MIT |

## Frontend
React, React Router, TanStack Query/Table, Recharts, Tailwind CSS, Vite, PostCSS, Autoprefixer: MIT. lucide-react: ISC. TypeScript: Apache-2.0.

## Herramientas opcionales
- Ollama: MIT. Modelo **Qwen3 4B/8B: Apache-2.0** (no usar Qwen2.5-3B, cuya licencia es solo de investigación).
- SearXNG: AGPL-3.0. Se ejecuta como servicio separado sin modificarlo, por lo que no afecta la licencia de WIDE RADAR.

## Decisiones sobre el stack pedido
- **PyMuPDF** se reemplazó por **pypdf**: PyMuPDF es AGPL-3.0, lo que obligaría a liberar el código si se distribuye.
- **spaCy** y **Scrapy** no se incluyeron en el MVP: las reglas por rol y Trafilatura cubren la extracción con menos peso de
  instalación en Windows. Pueden sumarse si las pruebas muestran que faltan personas por detectar (spaCy `es_core_news_md`, MIT).

## Datos
Cada fuente declara su licencia o términos en `config/sources/*.yaml` y en `SOURCE_REGISTRY.md`. Wikidata: CC0. Datos abiertos
de Argentina y Colombia: licencias abiertas de los portales. OCDS: según cada publicador.
