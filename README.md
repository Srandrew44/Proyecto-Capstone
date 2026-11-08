# MyPodo — gestión de citas podológicas a domicilio

Proyecto APT, Ingeniería en Informática, Duoc UC. Monolito modular con capas, en Django.

## Requisitos previos (Windows)

1. **Git para Windows**.
2. **Docker Desktop** con WSL2 activado. Abre Docker Desktop y espera a que indique que está corriendo.

No necesitas instalar Python ni PostgreSQL: todo corre dentro de contenedores.

## Primer arranque

En PowerShell, dentro de la carpeta del proyecto:

```powershell
git clone <URL-del-repositorio>
cd mypodo
.\tasks.ps1 up
```

Si PowerShell bloquea el script, ejecuta una vez: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

El primer comando crea `.env` a partir de `.env.example`. Cambia `SECRET_KEY` por un valor propio.
Luego `up` construye la imagen, espera a que PostgreSQL esté listo y aplica las migraciones.

| Qué | Dónde |
|---|---|
| Comprobación de la app | http://localhost:8000/salud/ |
| Panel de administración | http://localhost:8000/admin/ (crea un admin con `.\tasks.ps1 superuser`) |
| Correos de desarrollo (Mailpit) | http://localhost:8025 |

## Comandos

Ejecuta `.\tasks.ps1` sin argumentos para ver la lista. Los más usados:

```powershell
.\tasks.ps1 test        # pruebas
.\tasks.ps1 lint        # revisión de estilo
.\tasks.ps1 format      # corrige el estilo automáticamente
.\tasks.ps1 migrate     # aplica migraciones
.\tasks.ps1 down        # detiene todo
```

## Estructura

```
config/          ajustes (base, dev, test, prod), urls, wsgi/asgi
apps/
  cuentas/       Usuario, Paciente, Profesional, registro, login y permisos
  agenda/        Disponibilidad, Cita, Notificación (extensión btree_gist ya activada)
  clinica/       Consentimiento (B1); ficha, atención y derivación vendrán en B4
  chatbot/       Interacciones y triaje
  auditoria/     Registro de accesos y acciones sensibles (solo escritura)
integraciones/   correo y triaje (modelo de lenguaje y reglas)
```

Cada app usa la misma plantilla: `models.py`, `services.py` (escrituras y casos de uso),
`selectors.py` (consultas), `api/` (serializers, vistas, permisos) y `tests/`.

## API del hito B1

Autenticación por sesión con cookie. Los POST necesitan el token CSRF: se obtiene con
`GET /api/auth/csrf/` y se reenvía en el encabezado `X-CSRFToken`.

| Método y ruta | Quién | Qué hace |
|---|---|---|
| `GET /api/auth/csrf/` | todos | Entrega la cookie CSRF |
| `POST /api/auth/registro/` | anónimo | Crea cuenta y perfil de paciente (201) |
| `POST /api/auth/login/` | anónimo | Abre sesión (200) o responde 401 con un mensaje único |
| `POST /api/auth/logout/` | con sesión | Cierra la sesión (204) |
| `GET /api/auth/yo/` | con sesión | Datos de la cuenta actual |
| `GET /api/consentimientos/` | paciente | Lista sus consentimientos |
| `POST /api/consentimientos/` | paciente | Acepta uno: `{"tipo": "uso_chatbot"}` (201, o 200 si ya estaba vigente) |
| `POST /api/consentimientos/<id>/revocar/` | paciente | Revoca uno propio (el ajeno responde 404) |

Sin sesión, la API responde 403. El profesional no se registra solo: lo crea un administrador
desde el panel (Usuario con rol profesional y luego su Profesional).

## Reglas de trabajo

- Una rama por tarjeta de Trello: `tarjeta-<n>-descripcion` (por ejemplo `tarjeta-12-login`).
- Ninguna rama entra a `main` sin pull request revisado por la otra persona.
- Cada pull request debe pasar la CI (lint, formato, migraciones al día, pruebas y escaneo de secretos).
- Nunca subas `.env`, claves ni datos reales de pacientes.

## Crear el repositorio en GitHub (una sola vez, lo hace uno de los dos)

1. En GitHub: **New repository**, nombre `mypodo`, **Private**, sin README ni .gitignore.
2. En la carpeta del proyecto:
   ```powershell
   git init -b main
   git add .
   git commit -m "B0: base del proyecto"
   git remote add origin https://github.com/<usuario>/mypodo.git
   git push -u origin main
   ```
3. **Settings → Collaborators**: agrega a la otra persona.
4. **Settings → Branches → Add branch ruleset** (o *branch protection rule*) sobre `main`:
   exigir pull request, 1 aprobación y que pasen los checks de CI.
5. Opcional en local: `pip install pre-commit && pre-commit install` (aplica ruff y busca secretos antes de cada commit).

## Producción o demo expuesta

`config/settings/prod.py` activa cookies seguras, HTTPS y HSTS. Para una demo local sin certificado
puede relajarse con `SECURE_HTTPS=False`. Antes de exponer algo, ejecuta
`python manage.py check --deploy` con esos ajustes.

Para publicar en Render con la base en Neon, sigue [docs/DESPLIEGUE_RENDER.md](docs/DESPLIEGUE_RENDER.md).
