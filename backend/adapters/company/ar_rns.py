"""Argentina - Registro Nacional de Sociedades (datos.jus.gob.ar, CC-BY 4.0).

Descarga masiva (~118 MB zip, ~900 MB CSV) en streaming a data/raw, sin cargar el
archivo en memoria. Se indexa localmente SOLO lo necesario: sociedades con
actividad principal o secundaria ACTIVA en los códigos CLAE (AFIP) relevantes
para las industrias configuradas. Un registro en el RNS indica que la sociedad
existe/existió y declaró esa actividad; NO prueba actividad comercial actual.
"""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

from backend.adapters.base import CAIDA, OPERATIVO, Health, Record, SourceAdapter, register
from backend.models import utcnow

PACKAGE_API = "https://datos.jus.gob.ar/api/3/action/package_show?id=registro-nacional-de-sociedades"

# Códigos CLAE (AFIP) por industria. Granos: cultivo industrial, acopio, comercialización mayorista,
# molienda, aceiteras, semillas.
CLAE_BY_INDUSTRY = {
    "granos": {
        "11112", "11119", "11121", "11129", "11211", "11299", "13011", "13012",
        "461011", "461014", "462120", "462131", "462132",
        "104011", "104013", "106110", "106139", "106200",
    },
    "consumo_masivo": {"202311", "202312", "202320", "107301", "107309", "105010", "105020", "110411", "110412", "110420"},
}
# Tipos societarios relevantes (se descartan sociedades de hecho, unipersonales mínimas, etc. solo si se pide)
CORE_TYPES = ("SOCIEDAD ANONIMA", "SOCIEDAD DE RESPONSABILIDAD LIMITADA", "COOPERATIVA", "SOCIEDAD POR ACCIONES SIMPLIFICADA",
              "SOCIEDAD EN COMANDITA", "SOCIEDAD ANONIMA CON PARTICIPACION ESTATAL", "SOCIEDAD DEL ESTADO")


def _dt(v):
    try:
        return datetime.strptime(v[:16], "%Y-%m-%d-%H:%M")
    except (TypeError, ValueError):
        return None


@register
class RegistroNacionalSociedades(SourceAdapter):
    key = "ar_rns"
    engine = "M03"
    min_interval = 2.0

    def hosts(self):
        return ["datos.jus.gob.ar"]

    @property
    def raw_dir(self) -> Path:
        p = self.settings.data_dir / "raw" / "ar_rns"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def discover(self) -> dict:
        d = self.http.get(PACKAGE_API, api=True, conditional=False).json()["result"]
        res = []
        for r in d["resources"]:
            m = re.search(r"registro-nacional-sociedades-(\d{4})\.zip$", r.get("url") or "")
            if m:
                res.append({"year": int(m.group(1)), "url": r["url"], "updated": r.get("last_modified") or r.get("created"),
                            "name": r.get("name")})
        res.sort(key=lambda x: x["year"], reverse=True)
        return {"dataset_modified": d.get("metadata_modified"), "resources": res}

    def ensure_download(self, max_age_days: int = 60) -> tuple[Path, dict]:
        meta_p = self.raw_dir / "meta.json"
        meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
        info = self.discover()
        latest = info["resources"][0]
        zip_p = self.raw_dir / Path(latest["url"]).name
        if zip_p.exists() and meta.get("updated") == latest["updated"]:
            return zip_p, meta
        tmp = zip_p.with_suffix(".part")
        with self.http.client.stream("GET", latest["url"], timeout=600) as r:
            r.raise_for_status()
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes(1 << 20):
                    f.write(chunk)
        tmp.replace(zip_p)
        meta = {"url": latest["url"], "updated": latest["updated"], "year": latest["year"],
                "downloaded_at": utcnow().isoformat(), "dataset_modified": info["dataset_modified"]}
        meta_p.write_text(json.dumps(meta))
        return zip_p, meta

    def iter_companies(self, zip_p: Path, clae_codes: set[str], only_primary: bool = False):
        """Agrupa por CUIT (el CSV trae una fila por actividad)."""
        with zipfile.ZipFile(zip_p) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            with z.open(name) as fh:
                reader = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8-sig", newline=""))
                cur, acts, hit = None, [], False
                for row in reader:
                    cuit = row["cuit"]
                    if cur is not None and cuit != cur["cuit"]:
                        if hit:
                            yield cur, acts
                        cur, acts, hit = None, [], False
                    if cur is None:
                        cur = row
                    code = (row.get("actividad_codigo") or "").strip()
                    active = row.get("actividad_estado") == "AC"
                    acts.append({"code": code, "desc": row.get("actividad_descripcion"), "order": row.get("actividad_orden"),
                                 "active": active})
                    if active and code in clae_codes and (not only_primary or row.get("actividad_orden") == "1"):
                        hit = True
                if cur is not None and hit:
                    yield cur, acts

    def search(self, industry: str = "granos", province: str | None = None, only_primary: bool = False,
               limit: int = 5000, **_):
        codes = CLAE_BY_INDUSTRY.get(industry)
        if not codes:
            return
        zip_p, meta = self.ensure_download()
        n = 0
        for row, acts in self.iter_companies(zip_p, codes, only_primary):
            if province and province.lower() not in (row.get("dom_fiscal_provincia") or "").lower():
                continue
            desc = {}
            for a in acts:
                if a["desc"]:
                    desc[a["code"]] = a["desc"]
            act_list = [{"code": a["code"], "desc": desc.get(a["code"]), "primary": a["order"] == "1", "active": a["active"]}
                        for a in acts]
            yield Record(kind="company", data={
                "legal_name": row["razon_social"], "name": row["razon_social"], "country": "AR",
                "public_id": row["cuit"], "public_id_type": "CUIT", "company_type": row.get("tipo_societario"),
                "province": row.get("dom_fiscal_provincia"), "city": row.get("dom_fiscal_localidad"),
                "founded": row.get("fecha_hora_contrato_social", "")[:10],
                "activities": act_list, "matched_clae": sorted({a["code"] for a in acts if a["code"] in codes and a["active"]}),
                "registry_updated": row.get("fecha_hora_actualizacion", "")[:10],
                "dataset_updated": meta.get("updated")},
                source_url=meta.get("url"), published_at=_dt(row.get("fecha_hora_actualizacion")), method="descarga",
                excerpt=f"{row['razon_social']} (CUIT {row['cuit']}) — " + "; ".join(f"{a['code']} {desc.get(a['code']) or ''}" for a in acts if a['code'] in codes)[:300])
            n += 1
            if n >= limit:
                return

    def healthcheck(self):
        info = self.discover()
        if not info["resources"]:
            return Health(CAIDA, "Sin recursos descargables")
        r = info["resources"][0]
        return Health(OPERATIVO, f"Último recurso: {r['name']} (actualizado {r['updated'][:10]}). Dataset modificado {info['dataset_modified'][:10]}", 1)
