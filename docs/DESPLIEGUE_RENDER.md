# Despliegue en Render y Neon

La aplicación corre en Render (plan gratis) y la base PostgreSQL en Neon (plan gratis). `render.yaml` crea un solo servicio, `mypodo-web`, con Gunicorn y WhiteNoise.

**Usa solo datos ficticios.** Para datos reales de pacientes, el cliente debe autorizar antes que se guarden en estos servicios, y el asistente envía fotos de salud a Anthropic.

## Qué no hay en el plan gratis

Render no tiene plan gratis para tareas programadas, así que **no hay notificador en Render** (decisión del 08/11/2026). Mientras no se agregue, en el sitio publicado:

- **No salen correos** de reserva, cancelación ni recordatorio. Quedan guardados y salen cuando alguien corre las tareas a mano (paso 5). Además, Render bloquea el correo (SMTP) en los servicios web gratis.
- **Los reembolsos que fallaron no se reintentan solos**, y los pagos "por verificar" no se resuelven solos. El reembolso normal, al cancelar, sí funciona.
- **Las fotos del asistente no se borran solas** a los 7 días.
- **Lo que sí funciona solo:** las reservas impagas se liberan al reservar y al abrir "Mis citas".

Para tenerlo automático: crear en Render un **Cron Job** (mínimo US$1 al mes, pide tarjeta) con el comando `python manage.py enviar_notificaciones`, cada 15 minutos, y las mismas variables del sitio más las del correo (paso 5).

## 1. Antes de empezar

- El código que se despliega es la rama `main` de `Srandrew44/Proyecto-Capstone`. Lo que no esté subido ahí no se publica.
- Quien lo hace debe tener acceso de dueño al repositorio en GitHub (Sebastián).

## 2. Crear la base en Neon

> **Hecho el 08/11/2026.** El proyecto existe: **Mypodo** (`little-voice-96394216`, rama `production`, AWS us-east-2), en la cuenta de Sebastián. Usa **PostgreSQL 18**, no 16: Django 5.2 funcionó sin cambios (migraciones, `btree_gist` 1.8, restricciones y trigger de auditoría verificados). Ya tiene las migraciones y el escenario demo; falta el administrador.
>
> La cadena de conexión se obtiene con el CLI de Neon, sin escribirla en ningún archivo:
>
> ```bash
> npm i -g neon@latest
> neon login
> neon cs production --project-id little-voice-96394216
> ```

1. Crea una cuenta en https://neon.com (se puede entrar con GitHub).
2. Crea un proyecto:
   - **Postgres version:** 16, la misma que en Docker.
   - **Región:** AWS US East 2 (Ohio), cerca de Render.
   - **Nombre de la base:** `mypodo` (cualquiera sirve).
3. En **Connect**, copia la cadena de conexión:
   - Elige la **directa**: desactiva "Connection pooling", que pone `-pooler` en el nombre del servidor.
   - Debe terminar con `sslmode=require`.
   - Tiene esta forma: `postgresql://usuario:clave@ep-xxxx.us-east-2.aws.neon.tech/mypodo?sslmode=require`.
   - Guárdala en un lugar seguro: da acceso total a la base.

Neon gratis incluye 1 GB de datos y 100 horas de cómputo al mes. La base se apaga tras 5 minutos sin uso; la primera visita después tarda unos segundos más. Ya soporta la extensión `btree_gist`, que usa la agenda. La crea la primera migración.

## 3. Crear el sitio en Render

1. Crea una cuenta en https://dashboard.render.com con GitHub y autoriza el acceso a `Proyecto-Capstone`.
2. Elige **New → Blueprint**, selecciona el repositorio y la rama `main`. Render lee `render.yaml`.
3. Render pide los valores marcados como secretos. Se escriben solo en su panel:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | La cadena de Neon del paso 2. |
| `ANTHROPIC_API_KEY` | La clave de Anthropic para el asistente. Si aún no hay, déjala vacía: el asistente responde por reglas. |

4. Presiona **Apply**. La primera compilación tarda unos minutos.
   - `SECRET_KEY` la genera Render.
   - Las migraciones corren cada vez que arranca el sitio.
   - El dominio queda como `https://mypodo-web.onrender.com` (o parecido).

## 4. Comprobar

1. Abre `https://<sitio>.onrender.com/salud/`: debe responder `{"estado": "ok"}`.
2. Carga los datos iniciales (paso 5) y entra con una cuenta.
3. Reserva una hora y paga con la tarjeta de prueba de Webpay (abajo). Revisa la vuelta al comprobante.
4. **IP real detrás del proxy.** El bloqueo de intentos de login y la auditoría necesitan la IP del visitante, no la del proxy de Render:
   1. Busca tu IP pública en https://ifconfig.me.
   2. Haz un login fallido en el sitio publicado.
   3. Desde tu equipo (paso 5), revisa la IP guardada:

      ```powershell
      docker compose run --rm -e DATABASE_URL web python manage.py shell -c "from apps.auditoria.models import RegistroAuditoria as R; print(R.objects.filter(accion='login_fallido').order_by('-fecha').values_list('ip', flat=True)[:3])"
      ```

   4. Si sale tu IP, está bien. Si sale otra, ajusta `PROXIES_DE_CONFIANZA` en el panel y repite:
      - una `10.x` (interna de Render) significa que falta un proxy;
      - una de Cloudflare (por ejemplo `104.x`) significa que falta otro.

   **Medido el 08/11/2026:** el valor correcto es **3** (Cloudflare, el balanceador de Render y un proxy interno). Con 3 se guardó la IP real, y una IP inventada en `X-Forwarded-For` se ignoró.

## 5. Tareas desde un equipo del equipo (sin consola en Render)

Se corren desde la raíz del repositorio, en PowerShell, con Docker corriendo, apuntando a la base de Neon:

```powershell
$env:DATABASE_URL = "<cadena de conexión de Neon>"
```

**Datos iniciales (una vez):**

```powershell
docker compose run --rm -e DATABASE_URL web python manage.py migrate
docker compose run --rm -e DATABASE_URL web python manage.py cargar_escenario_demo
```

**Administrador**, con una contraseña nueva y segura:

```powershell
$env:DJANGO_SUPERUSER_PASSWORD = "<contraseña nueva>"
docker compose run --rm -e DATABASE_URL -e DJANGO_SUPERUSER_PASSWORD web python manage.py createsuperuser --noinput --email <correo> --nombre <nombre> --apellido <apellido>
```

**Tareas del notificador** (correos, pagos por verificar, reembolsos, fotos vencidas). Conviene correrlas antes de una demo:

```powershell
docker compose run --rm -e DATABASE_URL web python manage.py enviar_notificaciones
```

Los correos salen por el servidor que tenga tu `.env`: Mailpit en local o Gmail si lo configuraste (ver `.env.example`). Los correos a `@example.com` de la demo se anulan sin enviarse.

**Al terminar**, borra la cadena de la sesión:

```powershell
Remove-Item Env:DATABASE_URL, Env:DJANGO_SUPERUSER_PASSWORD -ErrorAction SilentlyContinue
```

**Proteger las cuentas demo (obligatorio en el sitio público).** El escenario demo crea las cuentas `@example.com` con una contraseña que está escrita en el código. Para cambiarla por una que solo conozca el equipo (no se ve al escribirla ni queda en el historial):

```powershell
$s = Read-Host "Clave nueva de las cuentas demo" -AsSecureString; $env:DEMO_CLAVE_NUEVA = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($s))
docker compose run --rm -e DATABASE_URL -e DEMO_CLAVE_NUEVA web python manage.py cambiar_claves_demo
Remove-Item Env:DEMO_CLAVE_NUEVA; Remove-Variable s
```

O para bloquearlas del todo: `docker compose run --rm -e DATABASE_URL web python manage.py cambiar_claves_demo --desactivar`. No afecta al administrador ni a cuentas reales.

## Pago con Webpay Plus (Transbank)

- Se usa el **ambiente de integración** (`TRANSBANK_AMBIENTE=integracion`): no se cobra dinero real ni se necesitan claves.
- La URL de retorno se arma sola con el dominio de Render.
- **Datos de prueba:**
  - Tarjeta VISA 4051 8856 0044 6623, CVV 123 y cualquier fecha futura.
  - En el banco simulado: RUT 11.111.111-1 y clave 123.
- **Para cobrar de verdad:**
  - El podólogo debe contratar Webpay Plus con Transbank y pasar su validación.
  - Después se agregan en el panel `TRANSBANK_AMBIENTE=produccion`, `TRANSBANK_CODIGO_COMERCIO` y `TRANSBANK_API_KEY`. Si falta alguno, la aplicación no arranca.
  - Con dinero real conviene tener el Cron Job: sin él, un reembolso que falla queda en `/admin/` → Pagos ("Reembolso pendiente") hasta que alguien corra las tareas.

## Límites conocidos

- **Primera visita:** el sitio gratis se duerme tras 15 minutos sin visitas y tarda cerca de un minuto en despertar. Neon suma unos segundos.
- **Región:** Render no tiene región en Sudamérica.
- **Fotos del asistente:** se guardan en la base (Render gratis no tiene disco persistente). Cuentan para el 1 GB de Neon hasta que se borran.
