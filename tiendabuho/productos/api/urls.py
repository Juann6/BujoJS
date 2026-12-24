"""Rutas de la API v1."""
from django.urls import include, path
from drf_spectacular.utils import extend_schema, extend_schema_view
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from usuarios.api import (
    CambiarClaveView, ConfirmarRecuperacionView, RecuperarClaveView, RegistroView, UsuarioAdminViewSet, YoView,
)

from .vistas import catalogo, operacion, reportes, ventas

router = DefaultRouter()
router.register('categorias', catalogo.CategoriaViewSet, basename='categoria')
router.register('colores', catalogo.ColorViewSet, basename='color')
router.register('tallas', catalogo.TallaViewSet, basename='talla')
router.register('productos', catalogo.ProductoViewSet, basename='producto')
router.register('variaciones', catalogo.VariacionViewSet, basename='variacion')
router.register('imagenes', catalogo.ImagenViewSet, basename='imagen')
router.register('descuentos', catalogo.DescuentoViewSet, basename='descuento')
router.register('pedidos', ventas.PedidoViewSet, basename='pedido')
router.register('ventas', ventas.VentaViewSet, basename='venta')
router.register('pagos', ventas.PagoViewSet, basename='pago')
router.register('saldos-a-favor', ventas.SaldoAFavorViewSet, basename='saldo-a-favor')
router.register('inventario/movimientos', operacion.MovimientoInventarioViewSet, basename='movimiento')
router.register('proveedores', operacion.ProveedorViewSet, basename='proveedor')
router.register('compras', operacion.CompraViewSet, basename='compra')
router.register('devoluciones', operacion.DevolucionViewSet, basename='devolucion')
router.register('caja/turnos', operacion.TurnoCajaViewSet, basename='turno')
router.register('gastos', operacion.GastoViewSet, basename='gasto')
router.register('categorias-gasto', operacion.CategoriaGastoViewSet, basename='categoria-gasto')
router.register('usuarios', UsuarioAdminViewSet, basename='usuario')

TokenObtener = extend_schema_view(post=extend_schema(tags=['Cuenta'], summary="Iniciar sesión (JWT)"))(TokenObtainPairView)
TokenRenovar = extend_schema_view(post=extend_schema(tags=['Cuenta'], summary="Renovar el token de acceso"))(TokenRefreshView)

urlpatterns = [
    path('pagos/webhook/', ventas.WebhookPagoView.as_view(), name='pago-webhook'),
    path('tienda/configuracion/', ventas.ConfiguracionPublicaView.as_view(), name='tienda-configuracion'),
    path('tienda/configuracion/completa/', ventas.ConfiguracionCompletaView.as_view(),
         name='tienda-configuracion-completa'),
    path('', include(router.urls)),
    path('auth/token/', TokenObtener.as_view(), name='token'),
    path('auth/token/renovar/', TokenRenovar.as_view(), name='token-renovar'),
    path('auth/registro/', RegistroView.as_view(), name='registro'),
    path('auth/yo/', YoView.as_view(), name='yo'),
    path('auth/recuperar/', RecuperarClaveView.as_view(), name='recuperar-clave'),
    path('auth/recuperar/confirmar/', ConfirmarRecuperacionView.as_view(), name='recuperar-clave-confirmar'),
    path('auth/cambiar-clave/', CambiarClaveView.as_view(), name='cambiar-clave'),
    path('reportes/ventas/', reportes.ReporteVentasView.as_view(), name='reporte-ventas'),
    path('reportes/mas-vendidos/', reportes.ReporteMasVendidosView.as_view(), name='reporte-mas-vendidos'),
    path('reportes/ganancia/', reportes.ReporteGananciaView.as_view(), name='reporte-ganancia'),
    path('reportes/inventario/', reportes.ReporteInventarioView.as_view(), name='reporte-inventario'),
    path('reportes/caja/', reportes.ReporteCajaView.as_view(), name='reporte-caja'),
    path('reportes/flujo-caja/', reportes.ReporteFlujoCajaView.as_view(), name='reporte-flujo-caja'),
    path('reportes/estado-resultados/', reportes.ReporteEstadoResultadosView.as_view(),
         name='reporte-estado-resultados'),
    path('esquema/', SpectacularAPIView.as_view(), name='esquema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='esquema'), name='docs'),
]
