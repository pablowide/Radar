# Publicar WIDE RADAR desde una PC de Wide con Cloudflare Tunnel (gratis)

La app corre en una PC con Windows de la oficina y Cloudflare la publica en `https://radar.widecreative.ai`
con HTTPS, **sin abrir puertos del router** y sin servidor en la nube. Costo: USD 0 (Cloudflare Tunnel es gratis; no pide tarjeta).

Requisitos:
- Una PC con Windows 10/11 que quede **siempre prendida** y con internet (8 GB de RAM; 16 GB si se usa la IA local).
- El DNS de `widecreative.ai` administrado en Cloudflare (plan Free). Si hoy está en otro proveedor, se migra
  en el paso 1 sin cortar el correo: Cloudflare copia los registros existentes, incluidos los MX.

## 1. Cuenta de Cloudflare y dominio (una vez)
1. Creá la cuenta en <https://dash.cloudflare.com/sign-up>.
2. **Add a domain** → `widecreative.ai` → plan **Free**.
3. Revisá que Cloudflare haya importado todos los registros (especialmente los **MX** del correo).
4. Cloudflare te muestra 2 *nameservers*. Cambiá los nameservers en el registrador del dominio por esos dos.
   La activación tarda de minutos a unas horas; Cloudflare avisa por email.

## 2. Crear el túnel (5 minutos)
1. En el panel de Cloudflare → **Zero Trust** (la primera vez elegí el plan Free; puede pedir un nombre de equipo).
2. **Networks → Tunnels → Create a tunnel** → tipo **Cloudflared** → nombre `wideradar`.
3. En *Install and run a connector* elegí **Windows** y **copiá el token** (el texto largo después de `service install`).
   No hace falta correr el comando que muestra: lo hace el script.
4. **Public hostname**: subdominio `radar`, dominio `widecreative.ai`, servicio **HTTP** → `localhost:8765`. Guardar.

## 3. Instalar y publicar en la PC
En PowerShell **como Administrador**, dentro de la carpeta Radar:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1 -WithOllama
powershell -ExecutionPolicy Bypass -File scripts\publish-cloudflare.ps1 -Domain radar.widecreative.ai -Token PEGAR_TOKEN -Admin tu.email@widecreative.ai
```
El segundo script:
- configura la app en modo público (HTTPS, cookies seguras, registro solo @widecreative.ai, admin creado por consola);
- instala `cloudflared` como servicio de Windows con el token;
- programa la app para arrancar **al encender la PC**, aunque nadie inicie sesión;
- evita que la PC se suspenda cuando está enchufada;
- crea el administrador (pide la contraseña).

Abrí `https://radar.widecreative.ai`. Listo.

## 4. Email para confirmar cuentas
Igual que en el servidor: en `.env` completá `WR_SMTP_HOST=smtp.gmail.com`, `WR_SMTP_PORT=587`, `WR_SMTP_USER`,
`WR_SMTP_PASSWORD` (contraseña de aplicación de Google Workspace) y `WR_SMTP_FROM`, y reiniciá con `stop.ps1` + `start.ps1`.
Sin SMTP, cada cuenta nueva queda pendiente de aprobación en **Configuración → Usuarios**.

Probar el envío: `.venv\Scripts\python -m backend.cli test-email tu.email@widecreative.ai` (con `$env:PYTHONPATH = (Get-Location)`).

## 5. Capa extra opcional: Cloudflare Access
Para que nadie fuera de Wide vea siquiera la pantalla de login: **Zero Trust → Access → Applications → Add → Self-hosted**,
dominio `radar.widecreative.ai`, política *Allow* con regla **Emails ending in** `@widecreative.ai`. Cloudflare pide un código
enviado al email antes de mostrar la app. Gratis hasta 50 usuarios. La app mantiene su propio login y roles igual.

## Mantenimiento
| Tarea | Cómo |
|---|---|
| Estado del túnel | Zero Trust → Networks → Tunnels (debe decir *Healthy*) |
| Reiniciar la app | `scripts\stop.ps1` y `scripts\start.ps1` |
| Actualizar | `git pull`, luego `scripts\install.ps1` y reiniciar |
| Backups | automáticos diarios en `backups\`; copiá uno por semana a otra unidad (`scripts\backup.ps1 -CopyTo D:\Respaldo`) |
| Despublicar | `cloudflared service uninstall` (la app sigue funcionando local) |

## A tener en cuenta
- Si la PC se apaga o pierde internet, la app no está disponible hasta que vuelva; las búsquedas en curso se retoman solas.
- La IP que ven las fuentes es la de la oficina (suele bloquearse menos que la de un data center).
- Los datos quedan en la PC de Wide; cuidá el acceso físico y usá BitLocker si el disco no está cifrado.
