# ⚽ Sport Zone

Tienda de artículos deportivos con una **API REST en FastAPI + MongoDB Atlas** y una **tienda web en Django** que la consume.

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)
![Django](https://img.shields.io/badge/Django-Tienda-092E20?logo=django&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-Atlas-47A248?logo=mongodb&logoColor=white)
![Render](https://img.shields.io/badge/API-Render-46E3B7?logo=render&logoColor=white)
![Vercel](https://img.shields.io/badge/Tienda-Vercel-000000?logo=vercel&logoColor=white)

## ✨ Qué hace

- Registro e inicio de sesión con **JWT** (roles `usuario` y `administrador`).
- **Catálogo** público con búsqueda por texto y filtro por deporte.
- **Pedidos**: el precio y el nombre se toman de la base de datos y el stock se descuenta de forma atómica.
- **Mis pedidos**: cada usuario ve su historial con productos, total, fecha y estado.
- **Diagnóstico** en `/estado/` para comprobar si la tienda encuentra la API.

## 🧱 Arquitectura

```mermaid
flowchart LR
    U[Navegador] --> D[Django<br/>django_app/<br/>Vercel]
    D -->|HTTP + JWT| A[FastAPI<br/>backend/<br/>Render]
    A --> M[(MongoDB Atlas)]
    F[frontend/index.html<br/>demo estática] -.-> A
```

La sesión de Django guarda el JWT que entrega la API; Django nunca habla directamente con la base de datos.

## 📁 Estructura

```
backend/        API FastAPI (app/core, app/db, app/models, app/routers)
django_app/     Tienda web en Django (config/ y store/)
frontend/       index.html de prueba que lista productos desde la API
```

## 🚀 Puesta en marcha local (Windows PowerShell)

### 1. API (FastAPI)

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # edita .env con tu URL de MongoDB Atlas
uvicorn app.main:app --reload
```

Documentación interactiva: <http://127.0.0.1:8000/docs>. Crea algunos productos desde ahí para ver el catálogo.

### 2. Tienda (Django)

En otra terminal:

```powershell
cd django_app
py -3.12 -m venv .venv-django
.venv-django\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DEBUG = "True"                      # necesario en local (cookies sin HTTPS)
$env:API_URL = "http://127.0.0.1:8000"   # dónde corre tu API
python manage.py runserver 8080
```

Abre <http://127.0.0.1:8080>.

## ⚙️ Variables de entorno

**API (`backend/.env` en local, panel de Render en producción)**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `MONGODB_URL` | Cadena de conexión de MongoDB Atlas | `mongodb+srv://USUARIO:PASSWORD@CLUSTER.mongodb.net/` |
| `MONGODB_DB_NAME` | Nombre de la base de datos | `tienda_db` |
| `SECRET_KEY` | Clave para firmar los JWT (larga y aleatoria) | — |
| `TOKEN_MINUTOS` | Duración del token | `60` |

**Tienda (variables de Vercel o `$env:` en local)**

| Variable | Descripción | Ejemplo |
| --- | --- | --- |
| `API_URL` | URL pública de la API `/` final | `https://taller-api2kevin-osorio3494620-1.onrender.com` |
 `PAGINA_URL` | URL pública de la tienda `/` final | `https://taller-api2kevin-osorio3494620.vercel.app/` |
| `SECRET_KEY` | Clave secreta de Django | — |
| `DEBUG` | `True` solo en local | `False` |

> 🔒 El archivo `.env` está en `.gitignore`: nunca lo subas. Solo se versiona la plantilla `.env.example`.

## ☁️ Despliegue

1. **MongoDB Atlas**: en *Network Access* permite la IP `0.0.0.0/0` para que Render pueda conectarse.
2. **API en Render**: *New + → Blueprint* y elige este repositorio (usa `render.yaml`). Escribe `MONGODB_URL` en el panel y despliega. Comprueba `https://TU-API.onrender.com/health`.
3. **Tienda en Vercel**: importa el repositorio con **Root Directory = `django_app`** y agrega `API_URL` (la URL real del paso anterior), `SECRET_KEY` y `DEBUG=False`.
4. Abre `https://TU-TIENDA.vercel.app/estado/`: debe responder `"ok": true`.

> ℹ️ En el plan gratis de Render la API se duerme tras unos minutos sin uso. La primera petición puede tardar cerca de un minuto.

## 🛠️ Solución de problemas

| Síntoma | Causa probable | Qué hacer |
| --- | --- | --- |
| «No se pudo conectar con la API» o 404 en `/estado/` | `API_URL` apunta a un servicio que no existe o cambió de nombre | Copia la URL actual desde el panel de Render y actualiza `API_URL` en Vercel; vuelve a desplegar |
| Tarda un minuto en cargar | La API gratis de Render estaba dormida | Espera y recarga |
| `/estado/` dice que MongoDB no responde | `MONGODB_URL` incorrecta o IP no permitida en Atlas | Revisa la cadena y *Network Access* |
| En local no se mantiene la sesión | Falta `DEBUG=True` | Defínelo antes de `runserver` |
| No aparecen mis pedidos | Sesión vencida (dura 1 hora) | Vuelve a iniciar sesión |

## 📚 Endpoints principales

🔒 = requiere `Authorization: Bearer <token>`.

| Método | Ruta | Descripción |
| --- | --- | --- |
| `GET` | `/` · `/health` | Estado de la API y de MongoDB |
| `POST` | `/usuarios/` | Registrar usuario |
| `POST` | `/usuarios/login` | Iniciar sesión (devuelve el JWT) |
| `GET` | `/usuarios/me` 🔒 | Perfil del usuario del token |
| `GET` | `/productos/` · `/productos/{id}` | Listar y consultar productos |
| `POST` `PATCH` `DELETE` | `/productos/` · `/productos/{id}` | Crear, editar y eliminar productos |
| `POST` | `/pedidos/` 🔒 | Crear pedido (descuenta stock) |
| `GET` | `/pedidos/` 🔒 | Mis pedidos (el administrador ve todos) |
| `GET` | `/pedidos/{id}` | Consultar un pedido |
| `PATCH` | `/pedidos/{id}/cancelar` · `/activar` | Cancelar o reactivar un pedido |

Páginas de la tienda: `/` catálogo · `/login/` · `/registro/` · `/pedidos/` mis pedidos · `/estado/` diagnóstico.
