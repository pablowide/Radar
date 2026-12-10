# SearXNG local (opcional)

SearXNG es un metabuscador open source (AGPL-3.0) que corre localmente. WIDE RADAR lo usa para descubrir sitios oficiales y
notas cuando las fuentes estructuradas no alcanzan. Sin SearXNG la búsqueda web abierta se omite y se avisa en el progreso.

En Windows se recomienda WSL (sin Docker Desktop):

```powershell
wsl --install -d Ubuntu
```

Dentro de Ubuntu:

```bash
sudo apt update && sudo apt install -y python3-venv git
git clone https://github.com/searxng/searxng.git ~/searxng && cd ~/searxng
python3 -m venv .venv && . .venv/bin/activate && pip install -U pip setuptools wheel && pip install -e .
cp searx/settings.yml ~/searxng-settings.yml
# En ~/searxng-settings.yml: server.secret_key aleatorio, server.bind_address "127.0.0.1", server.port 8080,
# search.formats: [html, json], server.limiter: false
SEARXNG_SETTINGS_PATH=~/searxng-settings.yml python searx/webapp.py
```

WSL reenvía `localhost:8080` a Windows, que es el valor por defecto de `WR_SEARXNG_URL`. WIDE RADAR espacia las consultas y las
guarda 12 h en caché para no abusar de los buscadores de origen.
