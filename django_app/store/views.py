import logging
from datetime import timezone as dt_timezone
from functools import wraps

import requests
from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_GET, require_POST

logger = logging.getLogger(__name__)

ROLES = {"usuario": "Usuario", "administrador": "Administrador"}

# En el plan gratis de Render la API se duerme y tarda ~50 s en despertar
TIMEOUT = 60  # segundos de espera máxima por la API


def llamar_api(metodo, ruta, token=None, **kwargs):
    """Hace una petición a la API FastAPI (agrega el JWT si se pasa `token`)."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    return requests.request(
        metodo, f"{settings.API_URL}{ruta}", headers=headers, timeout=TIMEOUT, **kwargs
    )


def mensaje_sin_conexion(error):
    """
    Registra el fallo en los logs (Vercel/Render) con la URL usada y devuelve
    un texto para el usuario. La URL solo se muestra en pantalla en modo DEBUG.
    """
    logger.warning("No se pudo conectar con la API (%s): %s", settings.API_URL, error)
    if settings.DEBUG:
        return f"No se pudo conectar con la API en {settings.API_URL}. ¿Está corriendo uvicorn?"
    return (
        "No se pudo conectar con la API. Si el servicio estaba dormido, "
        "espera un minuto e inténtalo de nuevo."
    )


def detalle_error(respuesta, por_defecto):
    """Saca el mensaje `detail` que devuelve FastAPI (si es un texto)."""
    try:
        detalle = respuesta.json().get("detail")
    except ValueError:
        return por_defecto
    if isinstance(detalle, str):
        return detalle
    if isinstance(detalle, list) and detalle:  # errores de validación (422)
        mensajes = [d.get("msg", "") for d in detalle if isinstance(d, dict)]
        texto = "; ".join(m for m in mensajes if m)
        return texto or por_defecto
    return por_defecto


def login_requerido(vista):
    """Si no hay JWT en la sesión, manda al login."""
    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if not request.session.get("token"):
            if request.method == "POST":
                messages.warning(request, "Inicia sesión para hacer tu pedido y vuelve a pulsar «Pedir».")
                return redirect("login")
            messages.warning(request, "Inicia sesión para continuar.")
            return redirect(f"{reverse('login')}?{urlencode({'next': request.get_full_path()})}")
        return vista(request, *args, **kwargs)
    return envoltura


def destino_seguro(request):
    """Devuelve la página a la que volver tras el login (solo rutas de este sitio)."""
    destino = request.POST.get("next") or request.GET.get("next")
    if destino and url_has_allowed_host_and_scheme(
        destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return destino
    return reverse("catalogo")


def login_view(request):
    if request.session.get("token"):
        return redirect(destino_seguro(request))

    siguiente = request.POST.get("next") or request.GET.get("next") or ""

    if request.method == "POST":
        email = request.POST.get("email", "").strip()
        password = request.POST.get("password", "")
        try:
            r = llamar_api("post", "/usuarios/login", json={"email": email, "password": password})
        except requests.RequestException as error:
            messages.error(request, mensaje_sin_conexion(error))
            return render(request, "store/login.html", {"email": email, "next": siguiente})

        if r.status_code == 200:
            datos = r.json()
            request.session.cycle_key()  # nueva sesión al autenticarse
            request.session["token"] = datos["access_token"]
            request.session["usuario"] = {
                "id": datos["usuario"].get("_id"),
                "username": datos["usuario"]["username"],
                "email": datos["usuario"]["email"],
                "full_name": datos["usuario"].get("full_name"),
                "rol": datos["usuario"].get("rol", "usuario"),
            }
            return redirect(destino_seguro(request))

        if r.status_code == 422:
            messages.error(request, "Revisa el formato del correo.")
        else:
            messages.error(request, detalle_error(r, "No se pudo iniciar sesión."))
        return render(request, "store/login.html", {"email": email, "next": siguiente})

    return render(request, "store/login.html", {"next": siguiente})


def registro(request):
    if request.session.get("token"):
        return redirect("catalogo")

    if request.method == "POST":
        form = {
            "username": request.POST.get("username", "").strip(),
            "email": request.POST.get("email", "").strip(),
            "full_name": request.POST.get("full_name", "").strip(),
            "rol": request.POST.get("rol", "usuario"),
        }
        password = request.POST.get("password", "")

        if form["rol"] not in ROLES:
            messages.error(request, "Elige un rol válido.")
            return render(request, "store/registro.html", {"form": form, "roles": ROLES})

        if password != request.POST.get("password2", ""):
            messages.error(request, "Las contraseñas no coinciden.")
            return render(request, "store/registro.html", {"form": form, "roles": ROLES})

        payload = {**form, "password": password}
        if not payload["full_name"]:
            payload["full_name"] = None
        try:
            r = llamar_api("post", "/usuarios/", json=payload)
        except requests.RequestException as error:
            messages.error(request, mensaje_sin_conexion(error))
            return render(request, "store/registro.html", {"form": form, "roles": ROLES})

        if r.status_code == 201:
            messages.success(request, "Cuenta creada. Ya puedes iniciar sesión.")
            return redirect("login")

        if r.status_code == 422:
            messages.error(
                request,
                "Datos inválidos: usuario de 3 a 50 caracteres, correo válido "
                "y contraseña de 6 a 72 caracteres.",
            )
        else:
            messages.error(request, detalle_error(r, "No se pudo crear la cuenta."))
        return render(request, "store/registro.html", {"form": form, "roles": ROLES})

    return render(request, "store/registro.html", {"form": {"rol": "usuario"}, "roles": ROLES})


@require_POST
def logout_view(request):
    request.session.flush()
    messages.info(request, "Sesión cerrada.")
    return redirect("login")


def catalogo(request):
    # El catálogo es público. Si hay sesión, solo comprobamos que el JWT siga vigente.
    token = request.session.get("token")

    try:
        if token:
            me = llamar_api("get", "/usuarios/me", token=token)
            if me.status_code == 401:
                request.session.flush()
                messages.warning(request, "Tu sesión expiró. Inicia sesión de nuevo para hacer pedidos.")

        r = llamar_api("get", "/productos/")
        r.raise_for_status()
        productos = r.json()
    except (requests.RequestException, ValueError) as error:
        logger.warning("Fallo al cargar el catálogo desde %s: %s", settings.API_URL, error)
        messages.error(request, "No se pudo cargar el catálogo desde la API.")
        return render(request, "store/catalogo.html", {"productos": [], "categorias": []})

    # Django no permite variables que empiecen con "_", así que pasamos _id -> id
    productos = [{**p, "id": p.get("_id")} for p in productos if p.get("activo", True)]

    categorias = sorted({p["categoria"] for p in productos if p.get("categoria")})

    q = request.GET.get("q", "").strip()
    categoria = request.GET.get("categoria", "").strip()
    if q:
        productos = [
            p for p in productos
            if q.lower() in p["nombre"].lower() or q.lower() in (p.get("descripcion") or "").lower()
        ]
    if categoria:
        productos = [p for p in productos if p.get("categoria") == categoria]

    return render(request, "store/catalogo.html", {
        "productos": productos,
        "categorias": categorias,
        "q": q,
        "categoria": categoria,
    })


@require_POST
@login_requerido
def pedido(request, producto_id):
    """Crea un pedido. Solo para usuarios con sesión iniciada."""
    token = request.session["token"]
    try:
        cantidad = max(1, int(request.POST.get("cantidad", 1)))
    except ValueError:
        cantidad = 1

    try:
        # OJO: ajusta la ruta y el JSON a lo que espere tu API FastAPI
        r = llamar_api("post", "/pedidos/", token=token,
                       json={"producto_id": producto_id, "cantidad": cantidad})
    except requests.RequestException as error:
        messages.error(request, mensaje_sin_conexion(error))
        return redirect("catalogo")

    if r.status_code in (200, 201):
        messages.success(
            request,
            format_html(
                '¡Pedido realizado! <a href="{}" class="alert-link">Ver mis pedidos</a>',
                reverse("mis_pedidos"),
            ),
        )
    elif r.status_code == 401:
        request.session.flush()
        messages.warning(request, "Tu sesión expiró. Inicia sesión de nuevo.")
        return redirect("login")
    else:
        messages.error(request, detalle_error(r, "No se pudo crear el pedido."))
    return redirect("catalogo")


def _fecha_local(texto):
    """Convierte la fecha ISO que devuelve la API (UTC) a la hora local de Django."""
    fecha = parse_datetime(texto) if texto else None
    if fecha is None:
        return None
    if timezone.is_naive(fecha):  # Mongo devuelve las fechas sin zona horaria (UTC)
        fecha = timezone.make_aware(fecha, dt_timezone.utc)
    return timezone.localtime(fecha)


@require_GET
@login_requerido
def mis_pedidos(request):
    """Lista los pedidos del usuario con sesión iniciada, del más reciente al más antiguo."""
    token = request.session["token"]
    mi_id = (request.session.get("usuario") or {}).get("id")
    # Para un administrador la API devuelve todos los pedidos: se pide solo los suyos.
    params = {"usuario_id": mi_id} if mi_id else None

    try:
        r = llamar_api("get", "/pedidos/", token=token, params=params)
    except requests.RequestException as error:
        messages.error(request, mensaje_sin_conexion(error))
        return render(request, "store/pedidos.html", {"pedidos": []})

    if r.status_code == 401:
        request.session.flush()
        messages.warning(request, "Tu sesión expiró. Inicia sesión de nuevo.")
        return redirect("login")
    if r.status_code != 200:
        messages.error(request, detalle_error(r, "No se pudieron cargar tus pedidos."))
        return render(request, "store/pedidos.html", {"pedidos": []})

    try:
        datos = r.json()
    except ValueError:
        messages.error(request, "La API devolvió una respuesta inesperada.")
        return render(request, "store/pedidos.html", {"pedidos": []})

    if mi_id:
        datos = [p for p in datos if p.get("usuario_id") == mi_id]

    pedidos = [
        {
            **p,
            "id": p.get("_id"),
            "codigo": (p.get("_id") or "")[-6:].upper(),
            "fecha": _fecha_local(p.get("created_at")),
        }
        for p in datos
    ]
    return render(request, "store/pedidos.html", {"pedidos": pedidos})


@require_GET
def estado_api(request):
    """
    Diagnóstico del despliegue: indica si la API configurada en API_URL responde.
    Útil cuando aparece «no se encuentra el link de la API».
    """
    resultado = {"api_url": settings.API_URL}
    try:
        r = llamar_api("get", "/health")
    except requests.RequestException as error:
        logger.warning("Diagnóstico: sin respuesta de %s: %s", settings.API_URL, error)
        resultado.update(
            ok=False,
            detalle="Sin respuesta: el servicio está apagado o dormido, o la URL de API_URL es incorrecta.",
        )
        return JsonResponse(resultado, status=503)

    resultado["status_code"] = r.status_code
    if r.status_code == 404:
        resultado.update(
            ok=False,
            detalle="La URL respondió 404: el servicio no existe o cambió de nombre. Revisa API_URL.",
        )
        return JsonResponse(resultado, status=502)

    try:
        resultado["respuesta"] = r.json()
    except ValueError:
        resultado["respuesta"] = None
    resultado["ok"] = r.status_code == 200
    if not resultado["ok"]:
        resultado["detalle"] = "La API responde pero MongoDB Atlas no: revisa MONGODB_URL y el acceso de red en Atlas."
    return JsonResponse(resultado, status=200 if resultado["ok"] else 502)