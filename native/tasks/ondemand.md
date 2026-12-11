
TAREA: "Investigación a pedido".
1. Si el mensaje adicional nombra una solicitud (requests/<id>), procesá esa. Si no, db_query requests con status == "pendiente" y procesá hasta 2, las más antiguas primero.
2. Para cada solicitud: marcala "en curso"; seguí su query, type, countries (vacío = LATAM sin Brasil), modules, depth, roles y notes. Plan: expandí términos (es/en/fr), buscá con consultas diferenciadas por módulo, abrí fuentes originales, contrastá, deduplicá contra lo que ya está en la base. Profundidad rápida ≈ 8 búsquedas; profunda ≈ 20; exhaustiva: seguí hasta saturar o agotar el uso.
3. Guardá el lote en imports/<run_id> con run.request_id = id de la solicitud y marcá la solicitud "completada".
