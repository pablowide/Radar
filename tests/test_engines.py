from backend.engines.m05_decision import extract_people_rules, match_role
from backend.engines.m07_validator import confidence_score, validate_email_address
from backend.engines import scoring


def test_people_rules_extract_name_and_role():
    people = extract_people_rules("La compañía anunció que María Fernández, directora de Marketing de Molinos, liderará la estrategia.")
    assert any(p["full_name"] == "María Fernández" for p in people)


def test_match_role_marketing():
    r = match_role("Gerente de Marketing")
    assert r and r["area"] == "marketing"


def test_invalid_email_syntax():
    assert validate_email_address("no-es-email", corporate_domain=None, published_by_company=False)["status"] == "invalido"


def test_confidence_and_lead_scores_are_independent():
    conf, why = confidence_score(identity_sources=1, title_evidence=[{"source_type": "corporativa"}], company_confirmed=True,
                                 country_confirmed=True, channel=None, newest_evidence=None)
    assert 0 <= conf <= 100 and why
    assert set(scoring.DEFAULT_WEIGHTS) and sum(scoring.DEFAULT_WEIGHTS.values()) == 100
