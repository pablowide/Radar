# Política de costo cero

1. Todo el software es open source con licencia permisiva (ver `docs/LICENSES.md`). El modelo Qwen3 es Apache 2.0.
2. No se usan APIs pagas de IA, scraping, proxies ni bases de contactos.
3. Conectores con plan gratuito (Hunter, DENUE, Mercado Público) son opcionales. Para Hunter la app verifica que la cuenta sea
   del plan Free y aplica un tope interno de 50 créditos por mes (`WR_HUNTER_MONTHLY_BUDGET`).
4. Al alcanzar una cuota gratuita la fuente queda en *cuota agotada* hasta la renovación. Nunca se compran créditos adicionales
   ni se crean cuentas extra.
5. Las cuotas y su consumo se ven en **Monitor**. Cada ejecución queda registrada en `job_runs`.
6. La infraestructura es la PC del usuario. No hay servicios en la nube.
