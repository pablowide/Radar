"""México - INEGI DENUE API. Token gratuito obligatorio (WR_INEGI_DENUE_TOKEN).
Se usa el método BuscarEntidad (por palabra clave, entidad federativa y rango de
registros) para evitar barridos geográficos masivos. Documentación:
https://www.inegi.org.mx/servicios/api-denue/"""
from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote

from backend.adapters.base import OPERATIVO, PENDIENTE_CONFIG, Health, NotConfigured, Record, SourceAdapter, register

BASE = "https://www.inegi.org.mx/app/api/denue/v1/consulta"
SIZE_LABEL = {"1": "0 a 5", "2": "6 a 10", "3": "11 a 30", "4": "31 a 50", "5": "51 a 100", "6": "101 a 250", "7": "251 y más"}


@register
class Denue(SourceAdapter):
    key = "mx_denue"
    engine = "M03"
    min_interval = 1.0

    def hosts(self):
        return ["www.inegi.org.mx"]

    def _token(self):
        if not self.settings.inegi_denue_token:
            raise NotConfigured("Falta WR_INEGI_DENUE_TOKEN (token gratuito: https://www.inegi.org.mx/app/api/denue/v1/tokenVerify.aspx)")
        return self.settings.inegi_denue_token

    def search(self, term: str, entidad: str = "00", start: int = 1, end: int = 200, min_size: int = 5, **_):
        """min_size: estrato mínimo (5 = 51+ empleados) para descartar comercios minoristas pequeños."""
        url = f"{BASE}/BuscarEntidad/{quote(term)}/{entidad}/{start}/{end}/{self._token()}"
        rows = self.http.get(url, api=True, cache_ttl=timedelta(days=30)).json()
        for r in rows if isinstance(rows, list) else []:
            estrato = str(r.get("Estrato") or "")
            code = next((k for k, v in SIZE_LABEL.items() if v in estrato), None)
            if code and int(code) < min_size:
                continue
            yield Record(kind="company", data={
                "name": r.get("Nombre"), "legal_name": r.get("Razon_social"), "country": "MX",
                "activity": r.get("Clase_actividad"), "size": estrato, "website": r.get("Sitio_internet") or None,
                "public_id": r.get("Id"), "public_id_type": "DENUE", "state": r.get("Ubicacion"),
                "institutional_email": r.get("Correo_e") or None, "phone": r.get("Telefono") or None},
                source_url="https://www.inegi.org.mx/app/mapa/denue/", method="api")

    def healthcheck(self):
        try:
            self._token()
        except NotConfigured as e:
            return Health(PENDIENTE_CONFIG, str(e))
        n = len(list(self.search("cerveceria", end=5, min_size=1)))
        return Health(OPERATIVO, f"{n} resultados de prueba", n)
