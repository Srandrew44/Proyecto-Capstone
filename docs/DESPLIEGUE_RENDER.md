# Despliegue en Render y Neon

La aplicación corre en Render y la base PostgreSQL en Neon. `render.yaml` crea dos servicios:

| Servicio | Qué hace | Costo |
|---|---|---|
| `mypodo-web` | El sitio, con Gunicorn y WhiteNoise. | Gratis. Se duerme tras 15 minutos sin visitas. |
| `mypodo-notificador` | Envía los correos pendientes cada 15 minutos. | De pago: Render no tiene plan gratis para tareas programadas y pide tarjeta. |

**Usa solo datos ficticios.** Para datos reales de pacientes, el cliente debe autorizar antes que se guarden en estos servicios.

## 1. Crear la base en Neon

1. Crea un proyecto en https://neon.com con **PostgreSQL 16** y la región **AWS US East 2 (Ohio)**.
2. Copia la cadena de conexión **directa**: sin `-pooler` en el nombre del servidor y con `sslmode=require`.

## 2. Crear los servicios en Render

1. Sube a GitHub los cambios de la rama `main`.
2. En https://dashboard.render.com elige **New → Blueprint** y conecta `Srandrew44/Proyecto-Capstone`.
3. Render pedirá estos valores. Se escriben solo en su panel:

| Variable | Valor |
|---|---|
| `DATABASE_URL` | La cadena de conexión de Neon. |
| `EMAIL_HOST_USER` | La cuenta de Gmail que envía. |
| `EMAIL_HOST_PASSWORD` | Su contraseña de aplicación, sin espacios. |
| `DEFAULT_FROM_EMAIL` | `MyPodo <cuenta@gmail.com>` |

`SECRET_KEY` la genera Render. Las migraciones corren cada vez que arranca el sitio.

## 3. Cargar los datos iniciales

El plan gratis no trae consola, así que los datos se cargan desde tu equipo. En PowerShell, desde la raíz del repositorio y con Docker corriendo:

```powershell
$env:DATABASE_URL = "<cadena de conexión de Neon>"
docker compose run --rm -e DATABASE_URL web python manage.py migrate
docker compose run --rm -e DATABASE_URL web python manage.py cargar_escenario_demo
```

Para crear el administrador, usa una contraseña nueva y segura:

```powershell
$env:DJANGO_SUPERUSER_PASSWORD = "<contraseña nueva>"
docker compose run --rm -e DATABASE_URL -e DJANGO_SUPERUSER_PASSWORD web python manage.py createsuperuser --noinput --email <correo> --nombre <nombre> --apellido <apellido>
Remove-Item Env:DATABASE_URL, Env:DJANGO_SUPERUSER_PASSWORD
```

El escenario demo crea cuentas con una contraseña conocida por el equipo. Sirve para una demo con datos ficticios, pero en un sitio público esas cuentas no deben guardar nada real.

## 4. Comprobar

1. Abre `https://<servicio>.onrender.com/salud/`: debe responder `{"estado": "ok"}`.
2. Entra con una cuenta y revisa una ficha y la descarga de un PDF.
3. Registra un paciente con un correo real y reserva una hora. La confirmación llega en la siguiente ejecución del notificador, hasta 15 minutos después.

## Límites conocidos

- **Correos:** Render bloquea SMTP en los servicios web gratis. Por eso los envía solo `mypodo-notificador`.
- **Frecuencia de correos:** Neon gratis da 100 horas de cómputo al mes (0,25 CU) y se apaga tras 5 minutos sin uso. Ejecutar el notificador más seguido mantendría la base encendida y podría agotar esas horas.
- **Primera visita:** puede demorar por el sitio dormido y por el arranque de la base.
- **Región:** Render no tiene región en Sudamérica.

## Pago con Webpay Plus (Transbank)

- Por defecto se usa el **ambiente de integración** de Transbank (`TRANSBANK_AMBIENTE=integracion`): no se cobra dinero real y no hace falta configurar nada más.
- La URL de retorno se arma sola con el dominio de Render (`https://<servicio>.onrender.com/pagos/webpay/retorno/`), así que no se registra en ninguna parte.
- Para cobrar de verdad, el podólogo debe contratar Webpay Plus con Transbank y pasar su proceso de validación. Después se cargan en el panel de Render `TRANSBANK_AMBIENTE=produccion`, `TRANSBANK_CODIGO_COMERCIO` y `TRANSBANK_API_KEY`. Si falta alguno, la aplicación no arranca, para evitar cobros con un comercio mal configurado.
- La tarea `mypodo-notificador` libera las horas cuyo pago venció y reintenta los reembolsos que fallaron, hasta 5 veces. Los que siguen fallando quedan en `/admin/` → Pagos, en estado "Reembolso pendiente".
- Datos de prueba de Transbank para la integración: tarjeta VISA 4051 8856 0044 6623, CVV 123 y cualquier fecha futura. En el banco simulado: RUT 11.111.111-1 y clave 123.
