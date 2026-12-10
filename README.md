# WIDE RADAR

Plataforma privada de inteligencia comercial B2B de Wide para Latinoamérica (sin Brasil; Puerto Rico como mercado adicional).
Encuentra empresas y decisores, licitaciones, concursos de agencia y señales comerciales, **con evidencia por cada dato**.

- Costo operativo: **USD 0**. Solo software open source y fuentes públicas gratuitas.
- Sin APIs de Claude, OpenAI ni Gemini. IA local opcional con Ollama (Qwen3); sin Ollama funciona con reglas.
- Corre en una PC con Windows 10/11, sin Docker. Datos en SQLite local.

## Publicarla en internet (gratis)

Dos guías, ambas con HTTPS y registro abierto solo para emails `@widecreative.ai` confirmados por email:
- [docs/DEPLOY_CLOUDFLARE.md](docs/DEPLOY_CLOUDFLARE.md): desde una PC de Wide con Cloudflare Tunnel (sin servidor ni tarjeta).
- [docs/DEPLOY_ORACLE.md](docs/DEPLOY_ORACLE.md): servidor Oracle Cloud *Always Free*.

## Instalación local (Windows)

```powershell
git clone https://github.com/pablowide/Radar.git
cd Radar
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -WithOllama -RegisterTasks
powershell -ExecutionPolicy Bypass -File scripts\start.ps1
```

Se abre `http://127.0.0.1:8765`. La primera vez pide crear el usuario administrador.

| Script | Qué hace |
|---|---|
| `scripts\install.ps1` | Instala Python 3.12 y Node LTS con winget si faltan, dependencias, compila la interfaz, crea `.env` y la base. `-WithOllama` instala Ollama y descarga el modelo. `-RegisterTasks` registra el inicio automático y el backup diario en el Programador de tareas. |
| `scripts\start.ps1` | Inicia el servidor en segundo plano (solo 127.0.0.1). Inicia Ollama si está instalado. |
| `scripts\stop.ps1` | Lo detiene. Las búsquedas en curso se reanudan desde el último paso al volver a iniciar. |
| `scripts\backup.ps1` | Backup en caliente comprimido (14 diarios + 8 semanales). `-CopyTo D:\Respaldo` deja otra copia. |

Requisitos: 8 GB de RAM (16 GB recomendados si se usa Ollama con `qwen3:8b`), 5 GB libres.

## Conectores opcionales gratuitos

Se cargan en `.env` (nunca en el repositorio). Sin ellos la plataforma funciona y marca esas fuentes como *pendiente de configuración*.

| Conector | Para qué | Cómo obtenerlo |
|---|---|---|
| `WR_INEGI_DENUE_TOKEN` | Directorio de empresas de México | Token gratuito de INEGI |
| `WR_MERCADOPUBLICO_TICKET` | Licitaciones de Chile en tiempo real | Ticket gratuito de ChileCompra |
| `WR_HUNTER_API_KEY` | Emails corporativos publicados | Solo plan Free; la app corta en 50 créditos/mes |
| SearXNG | Búsqueda web abierta | Ver [docs/SEARXNG.md](docs/SEARXNG.md) (WSL) |

## Uso

1. **Buscar**: texto libre ("Granos Argentina", "Unilever México", "licitaciones publicidad Colombia"). El motor arma un plan, lo muestra y lo ejecuta como trabajo persistente con progreso en vivo.
2. **Empresas / Decisores / Contactos**: cada dato muestra fuente, fecha, método y estado de verificación. Lo no encontrado dice "No encontrado".
3. **Oportunidades**: licitaciones públicas y concursos privados con estado (abierta, fecha desconocida, adjudicada...) y ajuste 0–100 con explicación.
4. **Señales**: cambios de agencia, de liderazgo, lanzamientos, expansión, rebranding. Son inferencias, no hechos.
5. **CRM** liviano, favoritos, alertas, exportación CSV/Excel y monitor de fuentes y cuotas.

Dos puntajes separados: **Confianza** (calidad del dato) y **Lead score** (potencial comercial, pesos configurables).

## Documentación

- [ARCHITECTURE.md](ARCHITECTURE.md): motores M01–M12, modelo de datos, cola de trabajos.
- [SOURCE_REGISTRY.md](SOURCE_REGISTRY.md): las fuentes, su estado real y sus límites.
- [TEST_REPORT.md](TEST_REPORT.md): pruebas con datos reales y resultados.
- [SECURITY.md](SECURITY.md) y [COST_POLICY.md](COST_POLICY.md).
- [docs/LICENSES.md](docs/LICENSES.md): licencias de dependencias y modelos.

## Desarrollo

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
PYTHONPATH=. .venv/bin/python -m backend.main      # API en :8765
cd frontend && npm ci && npm run dev               # interfaz en :5173 con proxy a la API
PYTHONPATH=. .venv/bin/python -m pytest tests
```
