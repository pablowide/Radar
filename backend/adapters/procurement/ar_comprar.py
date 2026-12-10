"""Argentina - COMPR.AR (portal nacional).

Estado comprobado (2026-12-10): el portal es ASP.NET WebForms y la búsqueda de
procesos se realiza mediante postbacks con estado de sesión; las réplicas
automatizadas del postback devuelven una pantalla de error. No se intenta evadirlo.

Lo que sí es accesible sin autenticación y sin postback: el listado público de la
portada "Procesos de compra con apertura próxima" (5 procesos). Se integra como
fuente PARCIAL; para cobertura completa se usan además:
  - Open Contracting: Provincia de Mendoza (OCDS, actualizado).
  - Consulta manual en comprar.gob.ar (enlace directo en cada oportunidad).
"""
from __future__ import annotations

from datetime import datetime

from bs4 import BeautifulSoup

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register
from backend.services.classify import detect_services

HOME = "https://comprar.gob.ar/?AspxAutoDetectCookieSupport=1"
TABLE_ID = "ctl00_CPH1_CtrlConsultasFrecuentes_gvListadoPliegos"


def _dt(v: str):
    try:
        return datetime.strptime(v.replace("Hrs.", "").strip(), "%d/%m/%Y %H:%M")
    except ValueError:
        return None


@register
class ComprAr(SourceAdapter):
    key = "ar_comprar"
    engine = "M08"
    min_interval = 3.0

    def hosts(self):
        return ["comprar.gob.ar"]

    def _rows(self):
        html = self.http.get(HOME, conditional=False).text
        t = BeautifulSoup(html, "lxml").find("table", id=TABLE_ID)
        if not t:
            return []
        out = []
        for tr in t.find_all("tr")[1:]:
            tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
            if len(tds) >= 5:
                out.append(tds)
        return out

    def search(self, only_relevant: bool = False, **_):
        for num, title, ptype, apertura, saf in self._rows():
            services, _ = detect_services(title)
            if only_relevant and not services:
                continue
            yield Record(
                kind="opportunity",
                data={
                    "external_id": num, "kind": "licitacion_publica", "title": title, "description": None,
                    "buyer": saf, "country": "AR", "published_at": None, "deadline_at": _dt(apertura),
                    "raw_status": "apertura próxima", "requirements": f"Tipo de proceso: {ptype}. Fecha de apertura de ofertas: {apertura}.",
                    "url": "https://comprar.gob.ar/BuscarAvanzado.aspx",
                    "submission_channel": "COMPR.AR con usuario de proveedor inscripto (buscar por número de proceso)",
                },
                source_url="https://comprar.gob.ar/", method="html", excerpt=f"{num} {title} {ptype} {apertura} {saf}",
            )

    def healthcheck(self) -> Health:
        rows = self._rows()
        if rows:
            return Health(OPERATIVO, f"Parcial: listado público de próximas aperturas ({len(rows)} procesos). La búsqueda completa requiere consulta manual.", len(rows))
        return Health(CAIDA, "No se encontró el listado público de la portada")
