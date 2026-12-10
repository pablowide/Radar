from datetime import timedelta

from backend.models import utcnow
from backend.services import classify
from backend.services.text import canonical_domain, normalize_company_name, normalize_url


def test_normalize_company_name_strips_legal_forms():
    assert normalize_company_name("Unilever de México, S. de R.L. de C.V.") == normalize_company_name("Unilever de Mexico")
    assert normalize_company_name("ACEITERA GENERAL DEHEZA S.A.") == "aceitera general deheza"


def test_domain_and_url_normalization():
    assert canonical_domain("https://www.Unilever.com.mx/marcas?x=1") == "unilever.com.mx"
    assert "utm_source" not in normalize_url("https://a.com/p?utm_source=x&id=3")


def test_opportunity_fit_relevant_vs_irrelevant():
    fit, services, _ = classify.opportunity_fit("Contratación de servicios de publicidad y campaña de comunicación institucional")
    assert fit >= 45 and services
    fit2, _, _ = classify.opportunity_fit("Adquisición de cemento y materiales de construcción")
    assert fit2 < 25


def test_opportunity_status_rules():
    now = utcnow()
    assert classify.opportunity_status(raw_status="active", deadline=now + timedelta(days=5), published=now) == "abierta_confirmada"
    assert classify.opportunity_status(raw_status="active", deadline=now - timedelta(days=1), published=now) == "cerrada"
    assert classify.opportunity_status(raw_status="active", deadline=None, published=now) == "fecha_desconocida"
    assert classify.opportunity_status(raw_status="adjudicado", deadline=None, published=now) == "adjudicada"


def test_pitch_and_signal_detection():
    assert classify.is_pitch_news("Banco X abre licitación de cuenta y convoca a agencias")
    st, _ = classify.classify_signal("Unilever nombra nueva directora de marketing para México")
    assert st == "cambio_liderazgo"


def test_brazil_is_detected_only_to_be_excluded(db):
    # detect_countries marca BR para que los motores lo descarten; nunca se guarda una empresa de Brasil.
    assert "BR" in classify.detect_countries("Campaña en Brasil")
    from backend.services.ingest import upsert_company
    import pytest
    with db.session_scope() as s, pytest.raises(Exception):
        upsert_company(s, {"name": "Empresa Brasileña", "country": "BR"})
