"""Caso 4 del pliego: persistencia y reanudación. Un trabajo cortado a mitad retoma sin repetir pasos."""
from backend.scheduler import jobs


def test_interrupted_job_resumes_from_checkpoint(db):
    calls = []

    @jobs.handler("test_steps")
    def _h(ctx, payload):
        for i in range(4):
            def work(i=i):
                calls.append(i)
                if i == 2 and payload.get("crash") and len(calls) == 3:
                    raise KeyboardInterrupt  # simula corte de luz a mitad del paso 2
                return {"i": i}
            ctx.step(f"paso{i}", work)

    jid = jobs.enqueue("test_steps", {"crash": True})
    try:
        jobs.run_one()
    except KeyboardInterrupt:
        pass
    from backend.models import SearchJob
    with db.session_scope() as s:
        j = s.get(SearchJob, jid)
        j.status = "en_curso"  # quedó así al cortarse el proceso
    assert jobs.recover_interrupted() == 1
    assert jobs.run_one()
    with db.session_scope() as s:
        assert s.get(SearchJob, jid).status == "completado"
    assert calls == [0, 1, 2, 2, 3], "los pasos 0 y 1 no se repiten"


def test_dedupe_key_avoids_duplicate_jobs(db):
    a = jobs.enqueue("refresh", {"schedule": "licitaciones"}, dedupe_key="refresh:licitaciones")
    b = jobs.enqueue("refresh", {"schedule": "licitaciones"}, dedupe_key="refresh:licitaciones")
    assert a == b
