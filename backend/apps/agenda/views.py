from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework.permissions import IsAuthenticated
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from apps.articulos.models import Articulo
from .models import Sesion
from .permissions import PermisoSesiones
from .serializers import AsignarPonenciaSerializer, ArticuloPorAsignarSerializer, PonenciaSerializer, SesionSerializer
from .services import asignar_ponencia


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
        sesiones = Sesion.objects.select_related('sala').prefetch_related('ponencias__articulo')
        evento = self.request.query_params.get('evento')
        if evento and evento.isdigit():
            sesiones = sesiones.filter(evento_id=evento)
        return sesiones


    @extend_schema(
        summary='Asignar un artículo a la sesión',
        description='Solo con rol activo de administrador o comité. El artículo debe estar aceptado, habilitado, '
                    'ser de la misma conferencia y línea temática, y no estar ya en la agenda. La hora se calcula '
                    'en el siguiente espacio libre de 45 minutos, sin cruzar a un autor con otra de sus ponencias.',
        request=AsignarPonenciaSerializer,
        responses={201: PonenciaSerializer},
    )
    @action(detail=True, methods=['post'], url_path='ponencias')
    def ponencias(self, request, pk=None):
        sesion = self.get_object()
        serializer = AsignarPonenciaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        ponencia = asignar_ponencia(sesion, serializer.validated_data['articulo'])
        return Response(PonenciaSerializer(ponencia).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary='Artículos aceptados sin sesión',
        description='Solo con rol activo de administrador o comité. Artículos aceptados y habilitados que todavía '
                    'no están en la agenda. Se filtra por conferencia con evento=<id>.',
        parameters=[OpenApiParameter('evento', int, description='Id de la conferencia')],
        responses={200: ArticuloPorAsignarSerializer(many=True)},
    )
    @action(detail=False, methods=['get'], url_path='articulos-por-asignar')
    def articulos_por_asignar(self, request):
        articulos = Articulo.objects.filter(activo=True, estado=Articulo.Estado.ACEPTADO, ponencia__isnull=True)
        evento = request.query_params.get('evento')
        if evento and evento.isdigit():
            articulos = articulos.filter(evento_id=evento)
        return Response(ArticuloPorAsignarSerializer(articulos, many=True).data)