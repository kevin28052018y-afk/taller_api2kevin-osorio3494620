from django.urls import path
 
from . import views
 
urlpatterns = [
    path("", views.catalogo, name="catalogo"),
    path("login/", views.login_view, name="login"),
    path("registro/", views.registro, name="registro"),
    path("logout/", views.logout_view, name="logout"),
    path("pedido/<str:producto_id>/", views.pedido, name="pedido"),
    path("pedidos/", views.mis_pedidos, name="mis_pedidos"),
    path("estado/", views.estado_api, name="estado_api"),
]