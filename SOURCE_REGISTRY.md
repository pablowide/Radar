# Registro de fuentes

Generado desde el catálogo (`config/sources/*.yaml`) y el estado real de la base de prueba.
Estado = lo que se observó en las corridas; *sin ejecutar* = la fuente está catalogada pero no se probó en este entorno.

| Fuente | Países | Tipo | Licencia / permiso | Límite gratuito | Estado | Ejecuciones | Máx. registros | Último error / nota |
|---|---|---|---|---|---|---|---|---|
| [SearXNG autohospedado](http://localhost:8080/search) `searxng_local` | ALL | api | AGPL-3.0 (software; se ejecuta aparte, sin modificar) · condicionado | Depende de cada motor habilitado; ver docs/SEARXNG.md | Pendiente de configuración (gratuita) | 23 | — | SearXNG no está corriendo en http://localhost:8080 (ConnectError) |
| [Bolsa de Comercio de Rosario - Entidades participantes](https://www.bcr.com.ar/es/sobre-bcr/relaciones-institucionales/entidades-participantes) `ar_bcr_entidades` | AR | html | Contenido público; robots.txt permite la ruta · condicionado |  | Operativa | 7 | 17 | Lista cámaras/asociaciones del sector granario (CIARA-CEC, acopiadores, corredores). Se usan para descubrir fuentes. |
| [CIARA-CEC (Cámara de la Industria Aceitera / Centro de Exportadores de Cereales)](https://www.ciaracec.com.ar/) `ar_ciara` | AR | html |  · no_verificado |  | Deshabilitada | 6 | — | Lista de socios. Requiere habilitar el host y revisar condiciones de uso. |
| [Unión Industrial Argentina](https://www.uia.org.ar/) `ar_uia` | AR | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Bolivia - CAINCO](https://www.cainco.org.bo/) `bo_cainco` | BO | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Chile - SOFOFA](https://www.sofofa.cl/) `cl_sofofa` | CL | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Asociación Argentina de Productores en Siembra Directa - AAPRESID](https://www.aapresid.org.ar/) `disc_asociacion_argentina_de_productores_en_siembra_directa_aapre` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Asociación Cadena de la Soja Argentina - ACSOJA](http://www.acsoja.org.ar/) `disc_asociacion_cadena_de_la_soja_argentina_acsoja` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Asociación Maíz y Sorgo Argentino - MAIZAR](http://www.maizar.org.ar/) `disc_asociacion_maiz_y_sorgo_argentino_maizar` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Asociación Semilleros Argentinos](http://www.asa.org.ar/) `disc_asociacion_semilleros_argentinos` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Cámara de Actividades Portuarias y Marítimas](http://camaracapym.com.ar/) `disc_camara_de_actividades_portuarias_y_maritimas` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Cámara de Agentes y Sociedades de Bolsa de Rosario](http://www.mervaros.com.ar/casb/) `disc_camara_de_agentes_y_sociedades_de_bolsa_de_rosario` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Cámara de Exportadores de Rosario](http://www.camaraexportadores.com.ar/) `disc_camara_de_exportadores_de_rosario` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Cámara de Industriales Molineros](http://www.camarademolineros.com.ar/Home/Institucional) `disc_camara_de_industriales_molineros` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Cámara de la Industria Aceitera de la República Argentina - CIARA y Centro de Exportadores de Cereales - CEC](http://www.ciaracec.com.ar/) `disc_camara_de_la_industria_aceitera_de_la_republica_argentina_ci` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Cámara de Puertos Privados Comerciales](http://www.camarapuertos.com.ar/) `disc_camara_de_puertos_privados_comerciales` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Centro de Corredores de Cereales de Rosario](http://www.centrodecorredores.org.ar/) `disc_centro_de_corredores_de_cereales_de_rosario` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Confederaciones Rurales Argentinas](http://www.cra.org.ar/) `disc_confederaciones_rurales_argentinas` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Rosario Administradora Sociedad Fiduciaria S.A.](http://www.rosfid.com.ar/) `disc_rosario_administradora_sociedad_fiduciaria_s_a_` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Sociedad de Acopiadores de Granos de la Provincia de Córdoba](http://www.acopiadorescba.com/) `disc_sociedad_de_acopiadores_de_granos_de_la_provincia_de_cordoba` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Sociedad de Cerealistas del Norte de la Provincia de Buenos Aires](http://www.sociedadcerealistas.com.ar/) `disc_sociedad_de_cerealistas_del_norte_de_la_provincia_de_buenos_` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Sociedad Gremial de Acopiadores de Granos](http://www.acopiadoresrosafe.com.ar/) `disc_sociedad_gremial_de_acopiadores_de_granos` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Sociedad Rural Argentina](http://www.sra.org.ar/) `disc_sociedad_rural_argentina` | AR | html |  · no_verificado |  | Descubierta, pendiente de aprobación | 0 | — |  |
| [Guatemala - AGEXPORT](https://www.export.com.gt/) `gt_agexport` | GT | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [CANACINTRA](https://canacintra.org.mx/) `mx_canacintra` | MX | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [México - COPARMEX](https://coparmex.org.mx/) `mx_coparmex` | MX | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Perú - ADEX](https://www.adexperu.org.pe/) `pe_adex` | PE | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Perú - Sociedad Nacional de Industrias](https://www.sni.org.pe/) `pe_sni` | PE | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Paraguay - Unión Industrial Paraguaya](https://www.uip.org.py/) `py_uip` | PY | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [BID - Adquisiciones de proyectos](https://www.iadb.org/es/como-trabajar-con-el-bid/adquisiciones-de-proyectos) `intl_bid` | ALL | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [UNGM - Naciones Unidas](https://www.ungm.org/Public/Notice) `intl_ungm` | ALL | html |  · no_verificado |  | Deshabilitada | 0 | — | La API de UNGM requiere registro; evaluar términos antes de activar. |
| [Banco Mundial - Procurement Notices API](https://search.worldbank.org/api/v2/procnotices) `intl_worldbank` | ALL | api | World Bank Terms of Use for Datasets (CC-BY 4.0) · permitido |  | Operativa | 5 | 2 |  |
| [Buenos Aires Compras (CABA)](https://www.buenosairescompras.gob.ar/) `ar_bac` | AR | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Boletín Oficial - Tercera sección (convocatorias)](https://www.boletinoficial.gob.ar/seccion/tercera) `ar_boletin_oficial` | AR | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [COMPR.AR (compras públicas nacionales)](https://comprar.gob.ar/) `ar_comprar` | AR | html | Datos públicos · condicionado |  | Operativa | 5 | 5 |  |
| [datos.gob.ar - Sistema de contrataciones electrónicas (COMPR.AR)](https://datos.gob.ar/dataset/modernizacion-sistema-contrataciones-electronicas-argentina) `ar_datos_compras` | AR | descarga | CC-BY 4.0 · permitido |  | sin_comprobar (sin ejecutar) | 0 | — |  |
| [Bolivia - SICOES](https://www.sicoes.gob.bo/) `bo_sicoes` | BO | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Chile - Mercado Público API](https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json) `cl_mercadopublico` | CL | api | Términos ChileCompra · permitido | Ticket gratuito; 10.000 solicitudes/día | Pendiente de configuración (gratuita) | 3 | — | Falta WR_MERCADOPUBLICO_TICKET (ticket gratuito de ChileCompra) |
| [Colombia - SECOP II Procesos de Contratación (Socrata)](https://www.datos.gov.co/resource/p6dx-8zbt.json) `co_secop2` | CO | api | Datos abiertos Colombia (uso libre) · permitido | API Socrata sin token: límite por IP (uso moderado); token d | Operativa | 5 | 500 |  |
| [Costa Rica - SICOP](https://www.sicop.go.cr/) `cr_sicop` | CR | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Cuba - fuentes oficiales](https://www.gacetaoficial.gob.cu/) `cu_oficial` | CU | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [República Dominicana - DGCP](https://www.dgcp.gob.do/) `do_dgcp` | DO | descarga |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Ecuador - SERCOP datos abiertos](https://datosabiertos.compraspublicas.gob.ec/PLATAFORMA/datos-abiertos) `ec_sercop` | EC | api |  · permitido |  | Deshabilitada | 0 | — |  |
| [Guatemala - GUATECOMPRAS](https://www.guatecompras.gt/) `gt_guatecompras` | GT | descarga |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Honduras - HonduCompras / ONCAE](https://honducompras.gob.hn/) `hn_honducompras` | HN | descarga |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Haití - CNMP](https://www.cnmp.gouv.ht/) `ht_cnmp` | HT | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Compras MX (datos abiertos)](https://comprasmx.buengobierno.gob.mx/datos-abiertos) `mx_comprasmx` | MX | descarga | Datos abiertos del Gobierno de México · permitido |  | solo_consulta_manual | 4 | 0 | Portal accesible (HTTP 200), pero las consultas y descargas usan solicitudes cifradas con captcha: solo consulta manual en https://comprasmx.buengobierno.gob.mx |
| [Diario Oficial de la Federación](https://www.dof.gob.mx/) `mx_dof` | MX | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Nicaragua - NicaraguaCompra](https://www.nicaraguacompra.gob.ni/) `ni_nicaraguacompra` | NI | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Open Contracting Data Registry](https://data.open-contracting.org/es/search/) `ocds_registry` | ALL | descarga | Según cada publicador (mayormente CC-BY / datos abiertos) · permitido |  | Operativa | 21 | 3341 | Se usa para descubrir y medir la frescura de cada publicación OCDS. Muchas son históricas: no implican licitaciones abiertas. |
| [Panamá - PanamaCompra](https://www.panamacompra.gob.pa/) `pa_panamacompra` | PA | api |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Perú - SEACE / Contrataciones Abiertas OECE](https://contratacionesabiertas.osce.gob.pe/) `pe_seace` | PE | descarga |  · permitido |  | Deshabilitada | 0 | — |  |
| [Puerto Rico - ASG / Registro Único de Subastas](https://www.asg.pr.gov/) `pr_asg` | PR | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Paraguay - DNCP API v3](https://www.contrataciones.gov.py/datos/api/v3/doc) `py_dncp` | PY | api | Datos abiertos DNCP · permitido |  | Deshabilitada | 0 | — |  |
| [El Salvador - COMPRASAL](https://www.comprasal.gob.sv/) `sv_comprasal` | SV | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Uruguay - ARCE (OCDS)](https://www.gub.uy/agencia-reguladora-compras-estatales/datos-y-estadisticas/datos-abiertos) `uy_arce` | UY | descarga |  · permitido |  | Deshabilitada | 0 | — |  |
| [Venezuela - Servicio Nacional de Contrataciones](http://www.snc.gob.ve/) `ve_snc` | VE | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Hunter.io (opcional, plan gratuito)](https://api.hunter.io/v2/) `hunter` | ALL | api | Términos de Hunter.io · permitido | Plan Free: 25 búsquedas + 50 verificaciones/mes (verificar v | Pendiente de configuración (gratuita) | 1 | — | Hunter es opcional: falta WR_HUNTER_API_KEY |
| [SIEM (Sistema de Información Empresarial Mexicano)](https://siem.economia.gob.mx/) `mx_siem` | MX | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [MAGyP - Guía de exportadores agropecuarios](https://www.magyp.gob.ar/new/0-0/programas/dma/guia_de_exportadores/guia-exportadores.php) `ar_magyp_exportadores` | AR | html |  · no_verificado |  | Deshabilitada | 6 | — | La URL indicada en la especificación devuelve 404 (comprobado 2026-12-10). Buscar la nueva ubicación. |
| [Chile - ProChile](https://www.prochile.gob.cl/) `cl_prochile` | CL | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Colombia - ProColombia](https://procolombia.co/) `co_procolombia` | CO | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Costa Rica - PROCOMER](https://www.procomer.com/) `cr_procomer` | CR | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Ecuador - PRO ECUADOR](https://www.proecuador.gob.ec/) `ec_proecuador` | EC | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Perú - PROMPERÚ](https://www.promperu.gob.pe/) `pe_promperu` | PE | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Paraguay - REDIEX](https://www.rediex.gov.py/) `py_rediex` | PY | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Uruguay XXI](https://www.uruguayxxi.gub.uy/) `uy_xxi` | UY | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [Wikidata (SPARQL + API)](https://query.wikidata.org/sparql) `wikidata` | ALL | api | CC0 1.0 (datos) · permitido | Consultas acotadas; timeout 60 s; respetar User-Agent policy | Operativa | 1 | 1 | Grupos, subsidiarias (P355), matriz (P749), propietario (P127), sitio oficial (P856), industria (P452), marcas. |
| [Ollama (IA local)](http://localhost:11434/api/chat) `ollama_local` | ALL | api | MIT (Ollama); modelo Qwen3 Apache-2.0 · permitido |  | pendiente_integracion (sin ejecutar) | 0 | — |  |
| [Adlatina](https://www.adlatina.com/) `media_adlatina` | AR, ALL | sitemap | Sitemap público; robots permite secciones editoriales · permitido |  | Operativa | 7 | 1555 | Sin RSS. La sección /nuevas-cuentas/ reporta cambios de agencia. |
| [Adweek](https://www.adweek.com/feed/) `media_adweek` | ALL | rss | Feed RSS público; robots permite · permitido |  | Operativa | 6 | 10 | Medio global: solo se retienen notas que mencionan países habilitados. |
| [Campaign](https://www.campaignlive.com/) `media_campaign` | ALL | html |  · no_verificado |  | Deshabilitada | 0 | — | Responde 403 (comprobado 2026-12-10). Contenido con paywall. |
| [Insider Latam](https://insiderlatam.com/feed/) `media_insiderlatam` | ALL | rss | Feed RSS público; robots permite · permitido |  | Operativa | 7 | 10 |  |
| [LatinSpots](https://www.latinspots.com/noticias) `media_latinspots` | ALL | html | Listado público; robots permite /noticia/ · permitido |  | Operativa | 7 | 36 |  |
| [Marketers by Adlatina](https://www.marketersbyadlatina.com/) `media_marketers` | ALL | html |  · prohibido |  | Deshabilitada | 0 | — | robots.txt prohíbe el acceso automatizado (Disallow: /). Solo consulta manual. |
| [Merca2.0](https://www.merca20.com/feed/) `media_merca20` | MX | rss | Feed RSS público; robots permite · permitido |  | Operativa | 7 | 300 |  |
| [Mercado Negro (Perú)](https://www.mercadonegro.pe/feed/) `media_mercadonegro` | PE | rss |  · no_verificado |  | Acceso restringido (no se evade) | 6 | — | robots.txt no permite https://www.mercadonegro.pe/feed/ |
| [PRODU](https://www.produ.com/feed) `media_produ` | ALL | rss | Feed RSS público; robots permite · permitido |  | Operativa | 7 | 20 |  |
| [Revista P&M](https://www.revistapym.com.co/) `media_revistapym` | CO | sitemap |  · condicionado |  | Operativa | 7 | 53 | robots.txt responde 403 a clientes automatizados: el cliente lo interpreta como 'no permitido' y la fuente queda restringida. |
| [Roastbrief](https://roastbrief.com.mx/feed/) `media_roastbrief` | MX | rss | Feed RSS público; robots permite · permitido |  | Operativa | 7 | 25 |  |
| [GDELT DOC 2.0 API](https://api.gdeltproject.org/api/v2/doc/doc) `gdelt_doc` | ALL | api | Uso libre con atribución (GDELT Project) · permitido | 1 consulta cada 5 segundos (impuesto por el servidor) | Pausada por límite | 8 | — | HTTP 429 en api.gdeltproject.org |
| [Registro Nacional de Sociedades (datos.jus.gob.ar)](https://datos.jus.gob.ar/dataset/registro-nacional-de-sociedades) `ar_rns` | AR | descarga | Creative Commons Attribution 4.0 (Datos Argentina) · permitido | Descarga masiva; ~118 MB comprimido; se actualiza bimestralm | Operativa | 3 | 3000 | CUIT, razón social, tipo societario, domicilio y actividades (CLAE AFIP). Un registro histórico NO prueba actividad actual. |
| [Colombia - RUES](https://www.rues.org.co/) `co_rues` | CO | html |  · no_verificado |  | Deshabilitada | 0 | — |  |
| [INEGI DENUE API](https://www.inegi.org.mx/app/api/denue/v1/consulta/) `mx_denue` | MX | api | Términos de libre uso de la información del INEGI · permitido | Token gratuito; sin cuota publicada (uso razonable) | Pendiente de configuración (gratuita) | 1 | — | Falta WR_INEGI_DENUE_TOKEN (token gratuito: https://www.inegi.org.mx/app/api/denue/v1/tokenVerify.aspx) |
| [Validación DNS/MX local (dnspython)]((DNS)) `dns_validator` | ALL | api | ISC · permitido |  | Operativa (sin ejecutar) | 0 | — |  |
| [Extractor web (páginas corporativas)]((dinámico)) `web_extractor` | ALL | html | Según cada sitio; se respeta robots.txt · condicionado |  | Operativa | 1 | 0 | HTTPX + Trafilatura + JSON-LD. Límite de páginas por dominio, sin rastreo recursivo. |
