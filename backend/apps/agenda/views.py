from django.db.models import Prefetch
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils.dateparse import parse_date
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework.permissions import IsAuthenticated
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.views import APIView
from apps.articulos.models import Articulo
from apps.eventos.models import Evento
from apps.usuarios.permissions import es_gestor, obtener_rol_activo
from .models import Ponencia, Sesion
from .permissions import PermisoSesiones
from .serializers import (
    AsignarPonenciaSerializer, ArticuloPorAsignarSerializer, GuardarPropuestaSerializer, MoverPonenciaSerializer,
    PonenciaSerializer, SesionAgendaSerializer, SesionSerializer,
)
from .services import (
    asignar_ponencia, avisar_cambio_agenda, calcular_propuesta, datos_ponencia, guardar_propuesta, mover_ponencia,
)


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
    partial_update=extend_schema(
        summary='Editar una sesión',
        description='Solo con rol activo de administrador o comité. Mismas validaciones de la creación. Si cambia '
                    'el horario o la fecha, sus ponencias se corren en el mismo orden. No se puede achicar por '
                    'debajo de sus ponencias ni cambiar la línea temática si tiene ponencias.',
    ),
    destroy=extend_schema(
        summary='Eliminar una sesión',
        description='Solo con rol activo de administrador o comité. No se permite si tiene ponencias asignadas.',
    ),

)
class SesionViewSet(viewsets.ModelViewSet):
    serializer_class = SesionSerializer
    permission_classes = [IsAuthenticated, PermisoSesiones]
    http_method_names = ['get', 'post', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        sesiones = Sesion.objects.select_related('sala').prefetch_related('ponencias__articulo')
        evento = self.request.query_params.get('evento')
        if evento and evento.isdigit():
            sesiones = sesiones.filter(evento_id=evento)
        return sesiones

    def perform_destroy(self, instance):
        if instance.ponencias.exists():
            raise ValidationError({'detail': 'No se puede eliminar una sesión con ponencias. Retíralas o muévelas primero.'})
        instance.delete()


    @extend_schema(
        summary='Asignar un artículo a la sesión',
        description='Solo con rol activo de administrador o comité. El artículo debe estar aprobado para publicación, habilitado, '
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
        summary='Artículos aprobados sin sesión',
        description='Solo con rol activo de administrador o comité. Artículos aprobados para publicación y habilitados que todavía '
                    'no están en la agenda. Se filtra por conferencia con evento=<id>.',
        parameters=[OpenApiParameter('evento', int, description='Id de la conferencia')],
        responses={200: ArticuloPorAsignarSerializer(many=True)},
    )
    @action(detail=False, methods=['get'], url_path='articulos-por-asignar')
    def articulos_por_asignar(self, request):
        articulos = Articulo.objects.filter(activo=True, estado=Articulo.Estado.APROBADO_PUBLICACION, ponencia__isnull=True)
        evento = request.query_params.get('evento')
        if evento and evento.isdigit():
            articulos = articulos.filter(evento_id=evento)
        return Response(ArticuloPorAsignarSerializer(articulos, many=True).data)


@extend_schema_view(
    destroy=extend_schema(
        summary='Retirar una ponencia de la agenda',
        description='Solo con rol activo de administrador o comité. El artículo vuelve a quedar sin sesión.',
    ),
)
class PonenciaViewSet(mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Ponencia.objects.select_related('sesion', 'articulo')
    serializer_class = PonenciaSerializer
    permission_classes = [IsAuthenticated, PermisoSesiones]

    def perform_destroy(self, instance):
        articulo, evento = instance.articulo, instance.sesion.evento
        antes = datos_ponencia(instance)
        instance.delete()
        transaction.on_commit(lambda: avisar_cambio_agenda(articulo, evento, antes))  # HU-32: sin "despues" = retirada

    @extend_schema(
        summary='Mover una ponencia a otra sesión',
        description='Solo con rol activo de administrador o comité. La sesión destino debe ser de la misma '
                    'conferencia y línea temática y tener cupo. La hora se calcula en su primer espacio libre.',
        request=MoverPonenciaSerializer,
        responses={200: PonenciaSerializer},
    )
    @action(detail=True, methods=['post'], url_path='mover')
    def mover(self, request, pk=None):
        ponencia = self.get_object()
        serializer = MoverPonenciaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        nueva = mover_ponencia(ponencia, serializer.validated_data['sesion'])
        return Response(PonenciaSerializer(nueva).data)




# HU-26: agenda de una conferencia para consultar. Los autores solo la ven publicada.
class AgendaView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary='Consultar la agenda de una conferencia',
        description='Cualquier rol con sesión. Los autores solo la ven si está publicada; el administrador y el '
                    'comité la ven siempre. Sesiones ordenadas por fecha y hora, con sus ponencias. Los artículos '
                    'deshabilitados no aparecen. Filtros opcionales: fecha (AAAA-MM-DD), sala y linea_tematica.',
        parameters=[
            OpenApiParameter('fecha', str, description='Fecha AAAA-MM-DD'),
            OpenApiParameter('sala', int, description='Id de la sala'),
            OpenApiParameter('linea_tematica', str, enum=Articulo.LineaTematica.values),
        ],
        responses={200: OpenApiResponse(description='conferencia y sesiones con sus ponencias')},
    )
    def get(self, request, evento_id):
        evento = get_object_or_404(Evento, pk=evento_id, activo=True)
        if obtener_rol_activo(request) is None:
            raise PermissionDenied('Debes elegir un rol para consultar la agenda.')
        if not evento.agenda_publicada and not es_gestor(request):
            raise PermissionDenied('La agenda de esta conferencia todavía no está publicada.')

        ponencias = (
            Ponencia.objects.filter(articulo__activo=True)  # Los deshabilitados no aparecen
            .select_related('articulo').prefetch_related('articulo__autores')
        )
        sesiones = evento.sesiones.select_related('sala').prefetch_related(Prefetch('ponencias', queryset=ponencias))

        params = request.query_params
        try:
            fecha = parse_date(params.get('fecha', ''))
        except ValueError:  # Una fecha imposible, como 2026-02-31, se ignora
            fecha = None
        if fecha:
            sesiones = sesiones.filter(fecha=fecha)
        if params.get('sala', '').isdigit():
            sesiones = sesiones.filter(sala_id=params['sala'])
        if params.get('linea_tematica') in Articulo.LineaTematica.values:
            sesiones = sesiones.filter(linea_tematica=params['linea_tematica'])

        return Response({
            'conferencia': {
                'id': evento.id, 'nombre': evento.nombre, 'fecha_inicio': evento.fecha_inicio,
                'fecha_fin': evento.fecha_fin, 'agenda_publicada': evento.agenda_publicada,
            },
            'sesiones': SesionAgendaSerializer(sesiones, many=True).data,
        })



# HU-49: propone la agenda sin guardar. El comite revisa la propuesta antes de aceptarla.
class PropuestaAgendaView(APIView):
    permission_classes = [IsAuthenticated, PermisoSesiones]

    @extend_schema(
        summary='Generar propuesta de agenda',
        description='Solo con rol activo de administrador o comite. Calcula una propuesta sin guardarla: asigna cada '
                    'articulo aprobado para publicacion y sin sesion a una sesion de su misma linea tematica con cupo disponible, en '
                    'bloques de 45 minutos y sin cruces de autor. Devuelve las asignaciones propuestas y los articulos '
                    'que no se pudieron asignar.',
        request=None,
        responses={200: OpenApiResponse(description='Propuesta calculada, sin guardar')},
    )
    def post(self, request, evento_id):
        evento = get_object_or_404(Evento, pk=evento_id, activo=True)
        propuesta = calcular_propuesta(evento)
        return Response({
            'evento': evento.id,
            'asignaciones': [
                {
                    'articulo': item['articulo'].id,
                    'titulo': item['articulo'].titulo,
                    'linea_tematica': item['articulo'].linea_tematica,
                    'linea_tematica_nombre': item['articulo'].get_linea_tematica_display(),
                    'sesion': item['sesion'].id,
                    'sala': item['sesion'].sala_id,
                    'sala_nombre': item['sesion'].sala.nombre,
                    'fecha': item['sesion'].fecha,
                    'hora_inicio': item['hora_inicio'],
                    'hora_fin': item['hora_fin'],
                }
                for item in propuesta['asignaciones']
            ],
            'no_asignados': [
                {
                    'articulo': item['articulo'].id,
                    'titulo': item['articulo'].titulo,
                    'linea_tematica': item['articulo'].linea_tematica,
                    'linea_tematica_nombre': item['articulo'].get_linea_tematica_display(),
                    'motivo': item['motivo'],
                }
                for item in propuesta['no_asignados']
            ],
        })


class PropuestaAgendaGuardarView(APIView):
    permission_classes = [IsAuthenticated, PermisoSesiones]

    @extend_schema(
        summary='Guardar propuesta de agenda',
        description='Solo con rol activo de administrador o comite. Guarda una propuesta aceptada: recibe las '
                    'asignaciones (articulo y sesion) y las crea revalidando las mismas reglas de la propuesta. '
                    'Si alguna asignacion ya no es valida, no se guarda ninguna.',
        request=GuardarPropuestaSerializer,
        responses={201: OpenApiResponse(description='Propuesta guardada')},
    )
    def post(self, request, evento_id):
        evento = get_object_or_404(Evento, pk=evento_id, activo=True)
        serializer = GuardarPropuestaSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        creadas = guardar_propuesta(evento, serializer.validated_data['asignaciones'])
        return Response({
            'evento': evento.id,
            'guardadas': len(creadas),
            'asignaciones': [
                {
                    'articulo': ponencia.articulo_id,
                    'titulo': ponencia.articulo.titulo,
                    'sesion': ponencia.sesion_id,
                    'sala_nombre': ponencia.sesion.sala.nombre,
                    'fecha': ponencia.sesion.fecha,
                    'hora_inicio': ponencia.hora_inicio,
                    'hora_fin': ponencia.hora_fin,
                }
                for ponencia in creadas
            ],
        }, status=status.HTTP_201_CREATED)


    # HU-79: publicar o despublicar la agenda de una conferencia
class PublicacionAgendaView(APIView):
    permission_classes = [IsAuthenticated, PermisoSesiones]

    @extend_schema(
        summary='Publicar la agenda',
        description='Solo con rol activo de administrador o comité. Requiere al menos una ponencia asignada. '
                    'Devuelve cuántos artículos aprobados quedaron sin sesión.',
        request=None,
        responses={200: OpenApiResponse(description='agenda_publicada y articulos_sin_sesion')},
    )
    def post(self, request, evento_id):
        evento = get_object_or_404(Evento, pk=evento_id, activo=True)
        if not Ponencia.objects.filter(sesion__evento=evento, articulo__activo=True).exists():
            raise ValidationError({'detail': 'La agenda necesita al menos una ponencia asignada para publicarse.'})

        evento.agenda_publicada = True
        evento.save(update_fields=['agenda_publicada', 'actualizado'])
        sin_sesion = Articulo.objects.filter(
            evento=evento, activo=True, estado=Articulo.Estado.APROBADO_PUBLICACION, ponencia__isnull=True,
        ).count()
        return Response({'agenda_publicada': True, 'articulos_sin_sesion': sin_sesion})

    @extend_schema(
        summary='Despublicar la agenda',
        description='Solo con rol activo de administrador o comité. Los autores dejan de verla.',
        request=None,
        responses={200: OpenApiResponse(description='agenda_publicada')},
    )
    def delete(self, request, evento_id):
        evento = get_object_or_404(Evento, pk=evento_id, activo=True)
        evento.agenda_publicada = False
        evento.save(update_fields=['agenda_publicada', 'actualizado'])
        return Response({'agenda_publicada': False})