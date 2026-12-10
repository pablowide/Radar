# Informe de pruebas

Corridas del 10/12/2026 con **datos reales**, desde un entorno en la nube con lista de hosts permitidos (no desde una PC de Wide).
Ollama y SearXNG no estaban instalados en ese entorno: todo corrió en modo reglas determinísticas, que es el modo de respaldo.
Los números salen de la base SQLite de prueba; nada es simulado.

## Pruebas automáticas

`PYTHONPATH=. .venv/bin/python -m pytest tests` → **28 pruebas, 28 pasan**.

| Archivo | Qué cubre |
|---|---|
| `test_text_classify.py` | Normalización de razones sociales (S.A., S. de R.L. de C.V.), dominios, URLs; compatibilidad de licitaciones; estados (abierta, cerrada, fecha desconocida, adjudicada); pitch y cambio de liderazgo; Brasil se detecta solo para excluirlo y no se puede guardar. |
| `test_security.py` | Bloqueo SSRF (localhost, red privada, metadatos de nube, credenciales en URL, puertos), neutralización de inyección de instrucciones, no se guardan celulares ni se deducen emails. |
| `test_engines.py` | Extracción de nombre y cargo por reglas, roles, emails inválidos, separación Confidence/Lead score. |
| `test_resilience.py` | 429 con Retry-After, cuota agotada, credencial faltante, respuesta malformada, robots.txt que prohíbe, beacon de Cloudflare que NO es CAPTCHA, Ollama ausente → reglas. |
| `test_jobs.py` | Corte a mitad de un paso y reanudación sin repetir pasos; deduplicación de trabajos. |

Las pruebas encontraron dos errores reales que se corrigieron: el extractor de personas aceptaba palabras en minúscula como parte del nombre ("anunció que María Fernández") y la detección de CAPTCHA confundía el script de Cloudflare de páginas normales con un desafío (afectaba a la Bolsa de Comercio de Rosario).

## Caso 1: Granos Argentina (profundo)

| Métrica | Resultado |
|---|---|
| Registro Nacional de Sociedades | 1.270.807 CUIT leídos; dataset actualizado al 18/09/2026 |
| Empresas del rubro guardadas | 2.539 (actividad CLAE de granos/oleaginosas/molienda; descartadas las de actividad secundaria sin escala) |
| Cámaras y asociaciones descubiertas (BCR) | 17, guardadas como fuentes **pendientes de aprobación** (ACSOJA, MAIZAR, CIARA-CEC, Centro de Corredores de Rosario, Sociedad Rural, etc.) |
| Sitio oficial por cruce con Wikidata | 5 confirmados por nombre y país: Molinos Río de la Plata, Ledesma, AGD, Morixe, Manfrey |
| Rastreo de sitios oficiales | Molinos: 7 páginas, 1 decisor (Agustín Llanos, CEO, publicado en su sitio; pendiente de verificación) y LinkedIn de empresa. Manfrey: formulario de contacto. AGD: robots.txt prohíbe → no se rastrea. |
| Emails | 0. Ningún sitio publicaba un email de marketing o compras; la app no inventa ni deduce direcciones. |

Limitación: el RNS no trae sitio web, así que la mayoría de las 2.539 empresas no tienen dominio. Con SearXNG instalado se suma la búsqueda de dominios por la web abierta.

## Caso 2: Unilever México (profundo)

| Métrica | Resultado |
|---|---|
| Grupo | Unilever (Wikidata Q157062), sitio unilever.com |
| Entidad local | "Unilever México" inferida, **pendiente de confirmación** (Wikidata no tiene una entidad mexicana) |
| Subsidiarias | 48 relaciones: 40 publicadas, 7 históricas (marcadas), 1 inferida. Desde esta versión se descartan las de mercados fuera de cobertura. |
| Marcas | 10, todas "pendiente de verificación" (Wikidata mezcla marcas vendidas o de otros mercados) |
| Sitio unilever.com.mx | 403 de Akamai incluso en robots.txt → **no se evade**; queda en consulta manual |
| Señales y decisores en noticias | 0: GDELT respondió 429 (límite de 1 consulta cada 5 s, IP compartida del entorno de prueba) |

Hay que repetir este caso desde la PC de Wide: GDELT y el sitio de Unilever pueden responder distinto desde otra IP.

## Caso 3: Licitaciones y concursos LATAM (AR, MX, CO y resto)

| Fuente | Resultado |
|---|---|
| SECOP II (Colombia) | 500 procesos recientes leídos por API, 26 relevantes, 12 con compatibilidad ≥ 40, 1 abierta con fecha límite publicada |
| OCDS (registro Open Contracting) | 10 publicaciones descargadas: Guatemala, Honduras, Ecuador, Rep. Dominicana, Uruguay, Perú, Paraguay, Chile, Mendoza (AR), Nuevo León (MX). Ventana de 120 días. |
| Banco Mundial | 2 avisos de servicios de comunicación (República Dominicana, adjudicados) |
| COMPR.AR | 5 aperturas próximas leídas de la portada; ninguna de servicios de agencia |
| Compras MX | Portal federal con solicitudes cifradas y captcha → **solo consulta manual** |
| Mercado Público (Chile) | API directa pendiente de ticket gratuito; Chile sí entra vía OCDS |
| Total | 924 procesos guardados, **316 con compatibilidad ≥ 40** (GT 165, DO 74, CL 60, CO 12, PY 3, UY 2) |

Conclusión honesta: los datos OCDS llegan con 1 a 3 meses de atraso (Perú hasta 03/10, Ecuador hasta 09/11), por lo que sirven sobre todo como **historial de quién compra publicidad y a quién se adjudica**, no como alertas de licitaciones abiertas. Las abiertas reales vienen de SECOP II y de los portales nacionales. Abiertas con fecha límite encontradas: "Fortalecimiento a la comunicación" (Contraloría de Arauca, CO) y "Servicio integral de promoción y publicidad" (INTECAP, GT, cierra el 19/01/2027).

Concursos privados en medios: 9 medios leídos (430 notas). Tras afinar el filtro se guardaron 9 señales con país (MX 7, AR 1, CR 1), por ejemplo la alianza Fiat–Mercado Libre en México o Subway–Soriana. No hubo notas de revisión de cuenta en esta ventana.

## Caso 4: Reinicio y persistencia

Se mató el proceso con `kill -9` tres veces durante corridas reales:
1. Durante licitaciones: al reiniciar, "Trabajos interrumpidos recuperados: 1" y el trabajo siguió solo.
2. Durante la descarga OCDS de Guatemala: SECOP II, Banco Mundial y COMPR.AR **no se repitieron** (sin nuevas ejecuciones en `job_runs`); retomó en la publicación pendiente.
3. Durante la búsqueda Granos AR: retomó en el paso de dominios.
No se generaron duplicados: las oportunidades se fusionan por fuente + identificador externo, las empresas por CUIT/QID/dominio/nombre.

## Caso 5: Fallos

| Fallo | Comportamiento observado |
|---|---|
| 429 (GDELT) | Fuente en "cuota agotada", pausada respetando Retry-After; el resto del trabajo siguió |
| Fuente caída / 403 (Mercado Negro, Campaign, unilever.com.mx) | Pausada como acceso restringido; sin reintentos agresivos |
| robots.txt prohíbe (AGD, Marketers by Adlatina) | No se consulta; queda para consulta manual |
| Falta credencial (DENUE, Mercado Público, Hunter, SearXNG) | "Pendiente de configuración", pausa de 1 h para no insistir |
| Cuota agotada | Probado en `test_resilience.py`: pausa hasta renovación, nunca compra créditos |
| Sin Ollama | Modo reglas, visible en la interfaz ("Modo reglas (sin IA local)") |
| Respuesta malformada | Se registra como error de la fuente y no frena el trabajo |
| Dataset desactualizado | RNS muestra su fecha de actualización; OCDS se documenta con su atraso |
| Sin contactos | La ficha muestra "No encontrado"; no se completa con datos supuestos |
| Contradicciones | Marcas e inferencias quedan "pendiente de verificación"; relaciones históricas separadas |

## Pendiente de verificar en la PC de Wide
- GDELT (bloqueado por IP compartida en la prueba).
- SearXNG en WSL y Ollama con `qwen3:4b`.
- Sitios de empresas que no estaban en la lista de hosts permitidos del entorno de prueba.
- Los scripts `.ps1` se escribieron para Windows 10/11 pero no se pudieron ejecutar en este entorno Linux.
