# Seguridad y uso responsable de datos

## Aplicación
- Escucha solo en `127.0.0.1`. Usuario y contraseña (Argon2, mínimo 10 caracteres), sesión JWT en cookie HttpOnly SameSite, 12 h.
- Límite de 8 intentos de login cada 15 minutos. Roles admin/usuario.
- Cabeceras: CSP estricta, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`.
- Credenciales solo en `.env` (excluido por `.gitignore`). La clave de sesión se genera en `data/.secret`.
- Toda URL externa pasa por un control anti-SSRF: solo http/https, sin credenciales embebidas, puertos estándar, solo IPs públicas.
- Descargas con tope de tamaño. Archivos externos se tratan como datos no confiables.
- El texto de páginas externas que va al modelo local se neutraliza contra instrucciones inyectadas, y la salida del modelo se valida con JSON Schema y se verifica contra el texto original.

## Publicación en internet
- `WR_PUBLIC_MODE=true`: HTTPS obligatorio (Caddy, certificados Let's Encrypt), HSTS, cookies `Secure`, `/auth/setup` desactivado
  (el primer administrador se crea por consola).
- Registro solo con emails de `WR_ALLOWED_EMAIL_DOMAINS` (por defecto widecreative.ai) y confirmación por enlace firmado (48 h).
  Sin SMTP configurado, las cuentas nuevas esperan aprobación de un administrador.
- Recuperación de contraseña con enlace de un solo uso (1 h). Cambiar la contraseña o desactivar a un usuario cierra sus sesiones.
- Respuestas genéricas en registro y recuperación: no revelan qué emails tienen cuenta. Límite de intentos por IP.
- Roles: *usuario* (consulta, búsquedas, CRM, exportación) y *admin* (usuarios, fuentes, pesos, programaciones, backups).
- La app, Ollama y SearXNG solo escuchan en 127.0.0.1; lo único expuesto es Caddy en 80/443. Servicio con usuario sin privilegios
  y sistema de archivos de solo lectura salvo datos, logs y backups.

## Datos personales
- Solo datos profesionales publicados por la empresa o por medios. No se guardan celulares, emails personales ni datos sensibles.
- Nunca se deducen ni se "arman" emails a partir de nombres. Un MX válido no se presenta como buzón confirmado.
- Sin scraping de LinkedIn ni de redes con sesión; solo se guarda la URL pública de la página de empresa si el sitio oficial la enlaza.
- Lista de exclusión: una persona marcada "no contactar" no se vuelve a guardar ni se exporta.
- Que un dato sea público no autoriza cualquier tratamiento: la app no envía comunicaciones; todo contacto requiere decisión humana.
- Para Argentina (Ley 25.326), México (LFPDPPP) y Colombia (Ley 1581) Wide debe definir base legal, aviso de privacidad y procedimiento de supresión antes de usar los datos para prospección.

## Fuentes
- Se respeta robots.txt, términos de uso y límites de frecuencia. Un 401/403 en robots.txt se interpreta como "no permitido".
- No se evaden CAPTCHA, bloqueos, autenticaciones ni paywalls: la fuente se pausa y se marca para consulta manual.
- No se crean cuentas múltiples para ampliar cuotas.
