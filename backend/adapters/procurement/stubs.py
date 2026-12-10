"""Conectores que requieren credenciales gratuitas del usuario o que no ofrecen
acceso automatizable. Hacen un healthcheck honesto y no generan datos ficticios."""
from __future__ import annotations

from datetime import datetime, timedelta

from backend.adapters.base import (OPERATIVO, PENDIENTE_CONFIG, SOLO_MANUAL, Health, NotConfigured, Record,
                                   SourceAdapter, register)
from backend.models import utcnow
from backend.services.classify import detect_services


@register
class MercadoPublicoCL(SourceAdapter):
    """Chile - API Mercado Público. Requiere ticket gratuito (WR_MERCADOPUBLICO_TICKET)."""
    key = "cl_mercadopublico"
    engine = "M08"
    min_interval = 2.0
    API = "https://api.mercadopublico.cl/servicios/v1/publico/licitaciones.json"

    def hosts(self):
        return ["api.mercadopublico.cl"]

    def _ticket(self):
        t = self.settings.mercadopublico_ticket
        if not t:
            raise NotConfigured("Falta WR_MERCADOPUBLICO_TICKET (ticket gratuito de ChileCompra)")
        return t

    def search(self, days: int = 3, **_):
        ticket = self._ticket()
        for i in range(days):
            day = (utcnow() - timedelta(days=i)).strftime("%d%m%Y")
            d = self.http.get(self.API, params={"fecha": day, "estado": "publicada", "ticket": ticket}, api=True).json()
            for l in d.get("Listado", []):
                services, _ = detect_services(l.get("Nombre", ""))
                if not services:
                    continue
                code = l.get("CodigoExterno")
                yield Record(kind="opportunity", data={
                    "external_id": code, "kind": "licitacion_publica", "title": l.get("Nombre"), "country": "CL",
                    "deadline_at": _cl_dt(l.get("FechaCierre")), "raw_status": "publicada",
                    "url": f"https://www.mercadopublico.cl/Procurement/Modules/RFB/DetailsAcquisition.aspx?idlicitacion={code}",
                    "submission_channel": "Mercado Público (proveedor registrado)"}, method="api")

    def healthcheck(self):
        try:
            self._ticket()
        except NotConfigured as e:
            return Health(PENDIENTE_CONFIG, str(e))
        d = self.http.get(self.API, params={"estado": "activas", "ticket": self._ticket()}, api=True, conditional=False).json()
        return Health(OPERATIVO, f"{d.get('Cantidad', 0)} licitaciones activas", d.get("Cantidad", 0))


def _cl_dt(v):
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


@register
class ComprasMX(SourceAdapter):
    """México - Compras MX. Estado comprobado 2026-12-10: el portal es una SPA cuyas
    consultas y descargas pasan por solicitudes cifradas con verificación anti-bot
    (captcha). No se automatiza. Para México se usan publicaciones OCDS estatales y
    consulta manual en el portal."""
    key = "mx_comprasmx"
    engine = "M08"

    def hosts(self):
        return ["comprasmx.buengobierno.gob.mx"]

    def search(self, **_):
        return []

    def healthcheck(self):
        r = self.http.get("https://comprasmx.buengobierno.gob.mx/datos-abiertos", conditional=False)
        return Health(SOLO_MANUAL, f"Portal accesible (HTTP {r.status}), pero las consultas y descargas usan solicitudes cifradas con captcha: solo consulta manual en https://comprasmx.buengobierno.gob.mx/sitiopublico/#/")
