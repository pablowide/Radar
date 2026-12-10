"""Hunter.io (OPCIONAL, plan gratuito). Sin API key la plataforma funciona igual.

Reglas de costo cero:
- Se consulta /v2/account antes de cada uso: si el plan no es gratuito o no quedan
  créditos, no se ejecuta nada.
- Tope interno mensual (WR_HUNTER_MONTHLY_BUDGET, default 50) aunque la cuota sea mayor.
- Nunca se compran créditos ni se cambia de plan: la API no lo permite y el código no lo intenta.
- Resultados en caché: no se repite una búsqueda vigente.
"""
from __future__ import annotations

from datetime import timedelta

from backend.adapters.base import (CUOTA_AGOTADA, OPERATIVO, PENDIENTE_CONFIG, Health, NotConfigured, QuotaExceeded,
                                   Record, SourceAdapter, register)

API = "https://api.hunter.io/v2"


@register
class Hunter(SourceAdapter):
    key = "hunter"
    engine = "M06"
    quota_period = "month"
    min_interval = 1.0

    def hosts(self):
        return ["api.hunter.io"]

    def quota_limit_effective(self):
        return self.settings.hunter_monthly_budget

    def _key(self):
        if not self.settings.hunter_api_key:
            raise NotConfigured("Hunter es opcional: falta WR_HUNTER_API_KEY")
        return self.settings.hunter_api_key

    def account(self) -> dict:
        d = self.http.get(f"{API}/account", params={"api_key": self._key()}, api=True, conditional=False).json()["data"]
        return d

    def _guard(self, kind: str):
        acc = self.account()
        plan = (acc.get("plan_name") or "").lower()
        if plan and plan not in ("free", "gratis"):
            raise NotConfigured(f"La cuenta de Hunter está en plan '{plan}': por política de costo cero solo se usa el plan Free")
        req = acc.get("requests", {}).get(kind, {})
        if req and req.get("available", 0) - req.get("used", 0) <= 0:
            raise QuotaExceeded(f"Hunter: sin créditos de {kind} disponibles este mes")
        self.consume_quota(1)

    def domain_search(self, domain: str, limit: int = 10):
        self._guard("searches")
        d = self.http.get(f"{API}/domain-search", params={"domain": domain, "limit": limit, "api_key": self._key()},
                          api=True, cache_ttl=timedelta(days=30)).json()["data"]
        for e in d.get("emails", []):
            yield Record(kind="contact", data={
                "email": e.get("value"), "first_name": e.get("first_name"), "last_name": e.get("last_name"),
                "position": e.get("position"), "department": e.get("department"), "type": e.get("type"),
                "hunter_confidence": e.get("confidence"), "verification": (e.get("verification") or {}).get("status"),
                "sources": [s.get("uri") for s in e.get("sources", [])[:5]], "domain": domain,
                "linkedin": e.get("linkedin")}, source_url=f"hunter.io domain-search:{domain}", method="hunter")

    def email_verifier(self, email: str) -> dict:
        self._guard("verifications")
        return self.http.get(f"{API}/email-verifier", params={"email": email, "api_key": self._key()}, api=True,
                             cache_ttl=timedelta(days=30)).json()["data"]

    def search(self, domain: str | None = None, **_):
        return self.domain_search(domain) if domain else []

    def healthcheck(self):
        try:
            acc = self.account()
        except NotConfigured as e:
            return Health(PENDIENTE_CONFIG, str(e))
        req = acc.get("requests", {})
        s = req.get("searches", {})
        if s and s.get("available", 0) - s.get("used", 0) <= 0:
            return Health(CUOTA_AGOTADA, f"Plan {acc.get('plan_name')}: búsquedas agotadas hasta {acc.get('reset_date')}")
        return Health(OPERATIVO, f"Plan {acc.get('plan_name')}; búsquedas {s.get('used')}/{s.get('available')}; reinicio {acc.get('reset_date')}")
