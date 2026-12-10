# Publicar WIDE RADAR en internet (Oracle Cloud, gratis)

Resultado: la app en `https://radar.widecreative.ai` (o en una dirección `sslip.io` si no querés tocar el DNS), con HTTPS,
registro abierto **solo para emails @widecreative.ai** confirmados por email, y la IA local y el buscador dentro del mismo servidor.

Costo: USD 0 con el plan *Always Free* de Oracle (2 CPU ARM, 12 GB de RAM, 200 GB de disco).

## 1. Crear la cuenta de Oracle Cloud (una vez)
1. Entrá a <https://cloud.oracle.com/free> y creá la cuenta. Piden una tarjeta solo para verificar identidad.
2. **Región principal**: elegí la más cercana con disponibilidad (por ejemplo *Brazil East (São Paulo)* o *Chile Central (Santiago)*).
   No se puede cambiar después y los recursos gratis solo existen en esa región.

## 2. Crear el servidor (unos 5 minutos)
1. Menú ☰ → **Compute → Instances → Create instance**.
2. **Image**: *Canonical Ubuntu 24.04*.
3. **Shape**: *Ampere* → `VM.Standard.A1.Flex` con **2 OCPU y 12 GB** de memoria.
   Si dice "Out of capacity", probá más tarde u otro *availability domain*.
4. **Networking**: dejá que cree una VCN nueva con subred pública y marcá *Assign a public IPv4 address*.
5. **SSH keys**: *Generate a key pair* y **descargá la clave privada** (la vas a necesitar para entrar).
6. *Create*. Anotá la **IP pública** que aparece en la ficha de la instancia.

## 3. Abrir los puertos web
En la ficha de la instancia → la subred → **Security Lists → Default Security List → Add Ingress Rules**:

| Source CIDR | Protocolo | Puerto |
|---|---|---|
| `0.0.0.0/0` | TCP | 80 |
| `0.0.0.0/0` | TCP | 443 |

(El instalador abre los mismos puertos en el firewall interno de Ubuntu.)

## 4. Dirección web
- **Con el dominio de Wide** (recomendado): en el DNS de widecreative.ai creá un registro `A` `radar` → la IP pública.
- **Sin tocar el DNS**: usá `IP-con-guiones.sslip.io`, por ejemplo `129-80-12-34.sslip.io`. Funciona con HTTPS sin configurar nada.

## 5. Instalar (unos 15 minutos)
Desde tu computadora (en Windows, PowerShell):
```bash
ssh -i ruta/a/la-clave.key ubuntu@IP_PUBLICA
```
Ya en el servidor:
```bash
sudo apt-get update && sudo apt-get install -y git
git clone https://github.com/pablowide/Radar.git
cd Radar
sudo bash deploy/oracle/install.sh --domain radar.widecreative.ai --admin tu.email@widecreative.ai
```
Al final te pide la contraseña del administrador. El certificado HTTPS se genera solo en el primer acceso.

> Si el repositorio es privado, `git clone` pide usuario y contraseña: usá tu usuario de GitHub y un
> *fine-grained token* de solo lectura del repo como contraseña.

Opciones: `--no-ollama` (sin IA local, ahorra RAM y disco), `--no-searxng` (sin buscador local).

## 6. Email para confirmar cuentas
Sin esto el registro funciona igual, pero cada cuenta nueva queda **pendiente de aprobación** en Configuración → Usuarios.

Con Google Workspace (gratis si Wide ya lo usa):
1. En la cuenta que va a enviar (ej. `radar@widecreative.ai`) activá la verificación en 2 pasos.
2. <https://myaccount.google.com/apppasswords> → crear una contraseña de aplicación.
3. En el servidor: `sudo nano /opt/wideradar/.env` y completá:
   ```
   WR_SMTP_HOST=smtp.gmail.com
   WR_SMTP_PORT=587
   WR_SMTP_USER=radar@widecreative.ai
   WR_SMTP_PASSWORD=la-contraseña-de-aplicación
   WR_SMTP_FROM=radar@widecreative.ai
   ```
4. `sudo systemctl restart wideradar`
5. Probar: `sudo -u wideradar bash -c 'cd /opt/wideradar && PYTHONPATH=. .venv/bin/python -m backend.cli test-email tu.email@widecreative.ai'`

## 7. Uso diario
- La gente entra a la URL → **Crear cuenta** con su email @widecreative.ai → confirma desde su correo → entra con rol *usuario*.
- Los administradores ven **Configuración → Usuarios** para aprobar, desactivar o dar rol admin.
  Solo los admin cambian fuentes, pesos de puntaje, programaciones y backups.
- Para habilitar otro dominio: `WR_ALLOWED_EMAIL_DOMAINS=widecreative.ai,otrodominio.com` en el `.env`.
- Para cerrar el registro: `WR_REGISTRATION_ENABLED=false`.

## Mantenimiento
| Tarea | Comando |
|---|---|
| Ver logs | `journalctl -u wideradar -f` |
| Reiniciar | `sudo systemctl restart wideradar` |
| Actualizar a una versión nueva | `cd ~/Radar && git pull && sudo bash deploy/oracle/install.sh --domain radar.widecreative.ai` |
| Backup manual | `sudo -u wideradar bash -c 'cd /opt/wideradar && PYTHONPATH=. .venv/bin/python -m backend.cli backup'` |
| Bajar un backup a tu PC | `scp -i clave.key ubuntu@IP:/opt/wideradar/backups/<archivo>.db.gz .` |

Los backups diarios quedan en `/opt/wideradar/backups` (14 diarios + 8 semanales). Conviene bajar uno por semana a otra ubicación.

## A tener en cuenta
- **Recuperación de instancias inactivas**: Oracle puede reclamar una instancia *Always Free* si durante 7 días usa menos del 20 %
  de CPU, red y memoria. Con Ollama cargado la memoria suele superar ese umbral; igual, mantené los backups al día.
- **IP de data center**: algunas fuentes (GDELT, sitios de empresas con Akamai/Cloudflare) bloquean más a servidores en la nube
  que a una oficina. La app las pausa y lo muestra en Motor y cuotas; no intenta evadir bloqueos.
- **Datos personales**: los datos profesionales de contactos quedan alojados en Oracle. Sumalo a la revisión legal (ver SECURITY.md).
