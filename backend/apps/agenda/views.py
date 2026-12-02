from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated
from .models import Sesion
from .permissions import PermisoSesiones
from .serializers import SesionSerializer


@extend_schema_view(
    list=extend_schema(
        summary='Listar sesiones de la agenda',
        description='Solo con rol activo de administrador o comité. Se filtra por conferencia con evento=<id>.',
        parameters=[OpenApiParameter('evento', int, description='Id de la conferencia')],
    ),
    create=extend_schema(
        summary='Crear sesión',
        description='Solo con rol activo de administrador o comité. La fecha debe estar dentro de la conferencia, '
                    'la duración debe ser múltiplo de 45 minutos y la sala debe estar activa y libre en ese horario.',
    ),
    retrieve=extend_schema(summary='Consultar una sesión', description='Solo con rol activo de administrador o comité.'),
)
class SesionViewSet(viewsets.ModelViewSet):
    serializer_class = SesionSerializer
    permission_classes = [IsAuthenticated, PermisoSesiones]
    http_method_names = ['get', 'post', 'head', 'options']  # Editar y borrar sesiones es HU-25

    def get_queryset(self):
        sesiones = Sesion.objects.select_related('sala')
        evento = self.request.query_params.get('evento')
        if evento and evento.isdigit():
            sesiones = sesiones.filter(evento_id=evento)
        return sesiones