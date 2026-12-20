from django.db import transaction
from django.db.models import ProtectedError
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from apps.eventos.models import Evento
from apps.usuarios.permissions import es_gestor, obtener_rol_activo
from .models import Articulo, AsignacionRevision, AvalCorreccion, Revision, VersionArticulo
from .permissions import PermisoArticulos
from .serializers import (
    ArticuloDetalleSerializer,
    ArticuloEdicionSerializer,
    ArticuloSerializer,
    AsignacionRevisionSerializer,
    AsignarRevisoresSerializer,
    ReemplazoPdfSerializer,
    VersionCorregidaSerializer,
    VersionFinalSerializer,
    VersionArticuloSerializer,
    RevisionSerializer,
    AvalCorreccionSerializer,
    DecisionVersionFinalSerializer,
    RespuestaAsignacionSerializer,
)
from .services import correccion_vigente, decidir_version_final, entregar_version_corregida, entregar_version_final, enviar_correo_asignacion, graficos_conferencia, historial_evaluaciones, mis_revisiones, registrar_aval_correccion, registrar_revision, responder_asignacion, resumen_autor
from django.shortcuts import get_object_or_404
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError



@extend_schema_view(
    list=extend_schema(
        summary='Consultar artículos',
        description='Administrador y comité ven todos los artículos; el autor solo los propios. No incluye deshabilitados.',
        parameters=[
            OpenApiParameter('buscar', str, description='Busca por título'),
            OpenApiParameter('autor', str, description='Busca por nombre de cualquier autor. Solo administrador y comité'),
            OpenApiParameter('estado', str, description='Estado del artículo'),
            OpenApiParameter('evento', int, description='Id de la conferencia'),
        ],
    ),

    retrieve=extend_schema(
        summary='Ver detalle del artículo',
        description='Administrador y comité ven cualquier artículo; el autor solo los propios. No incluye deshabilitados.',
    ),


    create=extend_schema(
        summary='Registrar artículo',
        description='Solo con rol activo de autor y dentro del plazo de postulación.',
    ),

    partial_update=extend_schema(
        summary='Modificar artículo',
        description='Solo el autor responsable, con rol activo de autor y dentro del plazo de postulación. Permite cambiar título, resumen, palabras clave y línea temática; el estado no se puede modificar.',
    ),
)
class ArticuloViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet): # El post viene heredado de CreateModelMixin y el resto de GenericViewSet, ListModelMixin agrega el GET para listar
    queryset = Articulo.objects.all()
    serializer_class = ArticuloSerializer
    permission_classes = [IsAuthenticated, PermisoArticulos]

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return ArticuloDetalleSerializer
        if self.action == 'partial_update':
            return ArticuloEdicionSerializer
        return super().get_serializer_class()

    # Nos permite filtrar los articulos que se devuelven en la lista, dependiendo del rol del usuario y de los parametros de busqueda que se le pasen en 
    #la url
    def get_queryset(self):
        articulos = Articulo.objects.filter(activo=True).select_related('evento') # filter saca los deshabilitados

        if obtener_rol_activo(self.request) == 'autor':
            articulos = articulos.filter(autor_responsable=self.request.user)

        buscar = self.request.query_params.get('buscar')
        autor = self.request.query_params.get('autor')
        estado = self.request.query_params.get('estado')
        evento = self.request.query_params.get('evento')


        if buscar:
            articulos = articulos.filter(titulo__icontains=buscar)
        if autor and es_gestor(self.request):
            articulos = articulos.filter(autores__nombre__icontains=autor).distinct()
        if estado:
            articulos = articulos.filter(estado=estado)
        if evento and evento.isdigit():  # Solo numeros, para que un valor raro no cause error
            articulos = articulos.filter(evento_id=evento)
        return articulos

    @extend_schema(
        summary='Evaluar artículo',
        description='Solo comité asignado, sin autoría propia, tras cerrar postulaciones y hasta el límite de revisión. Una evaluación por asignación. El resultado se calcula al registrar las tres evaluaciones: con dos o más votos iguales se acepta o se rechaza.',
        request=RevisionSerializer,
        responses={201: RevisionSerializer},
    )
    @action(detail=True, methods=['post'], url_path='evaluacion', serializer_class=RevisionSerializer)
    def evaluar(self, request, pk=None):
        articulo = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        revision = registrar_revision(request, articulo, serializer.validated_data)
        return Response(RevisionSerializer(revision).data, status=status.HTTP_201_CREATED)


    @extend_schema(
        summary='Avalar la version corregida',
        description='Solo con rol activo de comite y asignacion al articulo, sin autoria propia. '
                    'Exige el ID de la ultima version corregida y un comentario no vacio. '
                    'Una decision por revisor y version. Dos votos coincidentes actualizan el estado '
                    'sin esperar al tercero; el tercer revisor puede registrar su decision.',
        request=AvalCorreccionSerializer,
        responses={201: AvalCorreccionSerializer},
    )
    @action(detail=True, methods=['post'], url_path='aval-correccion', serializer_class=AvalCorreccionSerializer)
    def avalar_correccion(self, request, pk=None):
        articulo = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        aval = registrar_aval_correccion(request, articulo, serializer.validated_data)
        return Response(AvalCorreccionSerializer(aval).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary='Aprobar o rechazar la version final',
        description='HU-63. Solo comite, sin autoria propia. Exige la version final y la cesion de derechos entregadas. '
                    'Basta una decision por version. Al aprobar el articulo queda aprobado para publicacion; '
                    'al rechazar el comentario es obligatorio y el autor puede volver a entregar la version final.',
        request=DecisionVersionFinalSerializer,
        responses={201: DecisionVersionFinalSerializer},
    )
    @action(detail=True, methods=['post'], url_path='decision-final', serializer_class=DecisionVersionFinalSerializer)
    def decision_final(self, request, pk=None):
        articulo = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = decidir_version_final(request, articulo, serializer.validated_data)
        return Response(DecisionVersionFinalSerializer(decision).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary='Aceptar o rechazar la asignacion de revision',
        description='HU-74. Solo el revisor asignado, con rol de comite, antes de la fecha limite de revision. '
                    'Se responde una sola vez; al rechazar el motivo es obligatorio y el comite puede asignar a otro revisor.',
        request=RespuestaAsignacionSerializer,
        responses={200: AsignacionRevisionSerializer},
    )
    @action(detail=True, methods=['post'], url_path='asignacion', serializer_class=RespuestaAsignacionSerializer)
    def responder_asignacion(self, request, pk=None):
        articulo = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        asignacion = responder_asignacion(request, articulo, serializer.validated_data)
        return Response(AsignacionRevisionSerializer(asignacion).data)

    @extend_schema(
        summary='Consultar avales de la correccion vigente',
        description='Autor: solo sus articulos. Comite y administrador: consulta sin identidades de revisores. '
                    'Un revisor asignado debe registrar su aval de esta version antes de consultar los demas. '
                    'El estado se consulta en el detalle del articulo. Sin version corregida devuelve una lista vacia.',
        responses={200: AvalCorreccionSerializer(many=True)},
    )
    @action(detail=True, methods=['get'], url_path='avales-correccion')
    def avales_correccion(self, request, pk=None):
        articulo = self.get_object()
        version = correccion_vigente(articulo)
        avales = AvalCorreccion.objects.filter(version=version)
        if obtener_rol_activo(request) == 'comite':
            asignacion = articulo.asignaciones_revision.filter(revisor=request.user).first()
            if asignacion and not avales.filter(asignacion=asignacion).exists():
                raise PermissionDenied('Podras ver los demas avales cuando entregues el tuyo.')
        return Response(AvalCorreccionSerializer(avales, many=True).data)

    @extend_schema(
        summary='Mis revisiones asignadas',
        description='HU-66. Solo con rol activo de comite. Asignaciones del usuario que consulta, sin rechazadas ni '
                    'articulos deshabilitados, como pendiente (de aceptar), aceptada (sin evaluar) o evaluada, '
                    'con la fecha limite de revision de la conferencia.',
        responses={200: OpenApiResponse(description='Lista de asignaciones con su estado y fecha limite')},
    )
    @action(detail=False, methods=['get'], url_path='mis-revisiones')
    def mis_revisiones(self, request):
        return Response(mis_revisiones(request.user))

    @extend_schema(
        summary='Resumen del autor',
        description='Solo con rol activo de autor. Devuelve cuántos de sus artículos hay en cada estado, '
                    'sus acciones pendientes con la fecha límite y las próximas fechas límite de sus conferencias.',
        responses={200: OpenApiResponse(description='totales, pendientes y proximas_fechas')},
    )
    @action(detail=False, methods=['get'], url_path='resumen')
    def resumen(self, request):
        return Response(resumen_autor(request.user))


    @extend_schema(
        summary='Datos de los gráficos de una conferencia',
        description='Solo administrador y comité. Devuelve los artículos de la conferencia por estado y por '
                    'línea temática, las postulaciones por día y las evaluaciones completadas y pendientes '
                    'de cada revisor. No cuenta los artículos deshabilitados.',
        parameters=[OpenApiParameter('evento', int, required=True, description='Id de la conferencia')],
        responses={
            200: OpenApiResponse(description='evento, por_estado, por_linea_tematica, postulaciones_por_dia y evaluaciones_por_revisor'),
            400: OpenApiResponse(description='Falta el id de la conferencia o no es un número'),
            404: OpenApiResponse(description='La conferencia no existe'),
        },
    )
    @action(detail=False, methods=['get'], url_path='graficos')
    def graficos(self, request):
        evento_id = request.query_params.get('evento', '')
        if not evento_id.isdigit():
            raise ValidationError({'evento': 'Indica el id de la conferencia.'})
        evento = get_object_or_404(Evento, pk=evento_id)
        return Response(graficos_conferencia(evento))


    @extend_schema(
        summary='Consultar evaluaciones del artículo',
        description='Disponible para el autor (solo sus artículos), el comité y el administrador. No expone '
                    'la identidad de los revisores. Un revisor asignado que todavía no entrega su evaluación '
                    'recibe 403: solo puede ver las demás después de entregar la suya.',
        responses={200: RevisionSerializer(many=True)},
    )
    @action(detail=True, methods=['get'], url_path='evaluaciones')
    def evaluaciones(self, request, pk=None):
        # get_queryset limita al autor a sus propios artículos, por lo que un artículo ajeno responde 404.
        articulo = self.get_object()
        revisiones = Revision.objects.filter(asignacion__articulo=articulo)

        # Un revisor no debe ver las demás evaluaciones antes de entregar la suya, para no influir en su decisión
        if obtener_rol_activo(request) == 'comite':
            asignacion = articulo.asignaciones_revision.filter(revisor=request.user).first()
            if asignacion and not revisiones.filter(asignacion=asignacion).exists():
                raise PermissionDenied('Podrás ver las demás evaluaciones cuando entregues la tuya.')

        return Response(RevisionSerializer(revisiones, many=True).data)

    @extend_schema(
        summary='Historial de evaluaciones del artículo',
        description='HU-64. Evaluaciones de la revisión, avales de cada versión corregida y decisiones sobre la '
                    'versión final, ordenados por fecha. El autor solo ve sus artículos y nunca los nombres de los '
                    'revisores; administrador y comité ven los nombres. Un revisor asignado ve los registros de los '
                    'demás en cada etapa solo después de registrar el suyo.',
        responses={200: OpenApiResponse(description='Lista de tipo, decision, comentario, creado y revisor')},
    )
    @action(detail=True, methods=['get'], url_path='historial')
    def historial(self, request, pk=None):
        return Response(historial_evaluaciones(request, self.get_object()))



    @extend_schema(
        summary='Deshabilitar artículo', request=None, responses={204: None},
        description='Solo con rol activo de administrador o comité. Retira el artículo de las consultas '
        'sin borrar sus autores ni versiones. La acción es irreversible: la API no permite reactivarlo. '
        'Devuelve 404 si el artículo no existe o ya está deshabilitado. La interfaz debe pedir confirmación previa.',
    )
    @action(detail=True, methods=['post'], url_path='deshabilitar')
    def deshabilitar(self, request, pk=None):
        articulo = self.get_object()
        # Solo cambia la disponibilidad; conserva el estado de revision y los datos asociados.
        articulo.activo = False
        articulo.save(update_fields=['activo', 'actualizado'])
        if hasattr(articulo, 'ponencia'):  # Un articulo deshabilitado sale de la agenda
            articulo.ponencia.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(summary='Entregar una version corregida',
        description='El autor responsable con rol de autor puede entregar un PDF de hasta 10 MB antes del '
                    'cierre de correcciones. Cada entrega conserva la anterior y devuelve el ID de la nueva version.',
        responses={201: VersionCorregidaSerializer})
    @action(detail=True, methods=['post'], url_path='version-corregida', serializer_class=VersionCorregidaSerializer,
            parser_classes=[MultiPartParser])
    def version_corregida(self, request, pk=None):
        articulo = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version = entregar_version_corregida(articulo, request.user, serializer.validated_data['archivo'])
        return Response(self.get_serializer(version).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary='Entregar la version final',
        description='Solo el autor responsable con rol de autor, tras el aval de la correccion vigente y antes '
                    'del cierre final. Enviar archivo y cesion_copyright en multipart, ambos PDF de hasta 10 MB.',
        responses={201: VersionFinalSerializer})
    @action(detail=True, methods=['post'], url_path='version-final', serializer_class=VersionFinalSerializer,
            parser_classes=[MultiPartParser])
    def version_final(self, request, pk=None):
        articulo = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        version = entregar_version_final(articulo, request.user, **serializer.validated_data)
        return Response(self.get_serializer(version).data, status=status.HTTP_201_CREATED)

    @extend_schema(summary='Subir PDF inicial',
                description='Solo el autor responsable, dentro del plazo de postulación. Solo PDF del tamaño máximo permitido.')
    @action(detail=True, methods=['post'], url_path='pdf', serializer_class=VersionArticuloSerializer, parser_classes=[MultiPartParser])
    def pdf(self, request, pk=None):
        articulo = self.get_object()
        contexto = {**self.get_serializer_context(), 'articulo': articulo}
        serializer = self.get_serializer(data=request.data, context=contexto)
        serializer.is_valid(raise_exception=True)
        serializer.save(articulo=articulo, tipo=VersionArticulo.Tipo.INICIAL)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


    @extend_schema(
        summary='Descargar PDF del artículo',
        description='Devuelve un enlace temporal (5 minutos) a la versión vigente del PDF, o a la versión '
                    'indicada con version=<id>. El autor solo puede descargar los de sus artículos; el comité '
                    'y el administrador, los de cualquiera. Un artículo deshabilitado, ajeno o sin PDF responde 404.',
        parameters=[OpenApiParameter('version', int, description='Id de una versión anterior')],
        responses={200: OpenApiResponse(description='Enlace temporal con la url, el tipo y la fecha de la versión')},
    )
    @action(detail=True, methods=['get'], url_path='descargar')
    def descargar(self, request, pk=None):
        # get_queryset ya deja fuera los deshabilitados y, para el autor, los artículos ajenos
        articulo = self.get_object()
        versiones = articulo.versiones.order_by('-creado', '-pk')  # La más reciente es la vigente

        version_id = request.query_params.get('version')
        if version_id:
            versiones = versiones.filter(pk=version_id) if version_id.isdigit() else versiones.none()

        version = versiones.first()
        if version is None:
            raise NotFound('El artículo no tiene ese PDF.' if version_id else 'El artículo todavía no tiene PDF.')

        # HU-22: con documento=cesion se descarga la cesion de derechos que acompaña a la version final
        archivo = version.cesion_copyright if request.query_params.get('documento') == 'cesion' else version.archivo
        if not archivo:
            raise NotFound('Esta versión no tiene cesión de derechos.')

        # Cada llamada genera un enlace firmado nuevo
        return Response({'url': archivo.url, 'tipo': version.tipo, 'creado': version.creado})

    @extend_schema(
        summary='Historial de versiones del artículo',
        description='El autor solo ve sus artículos; el comité y el administrador, cualquiera. Lista las versiones '
                    '(inicial, corregidas y final) de la más reciente a la más antigua e indica cuál es la vigente '
                    'y si tiene cesión de derechos. Cada PDF se abre con el endpoint de descarga.',
        responses={200: OpenApiResponse(description='Lista de versiones con id, tipo, fecha, vigente y tiene_cesion')},
    )
    @action(detail=True, methods=['get'], url_path='versiones')
    def versiones(self, request, pk=None):
        articulo = self.get_object()
        historial = articulo.versiones.order_by('-creado', '-pk')  # La primera es la vigente
        return Response([
            {
                'id': version.pk,
                'tipo': version.tipo,
                'tipo_nombre': version.get_tipo_display(),
                'creado': version.creado,
                'vigente': indice == 0,
                'tiene_cesion': bool(version.cesion_copyright),
            }
            for indice, version in enumerate(historial)
        ])



    @extend_schema(summary='Quitar coautor', request=None, responses={204: None},
                parameters=[OpenApiParameter('autor_id', int, OpenApiParameter.PATH, description='Id del coautor')],
                description='Solo el autor responsable y dentro del plazo de postulación. No permite quitar al autor responsable.')
    @action(detail=True, methods=['delete'], url_path=r'autores/(?P<autor_id>\d+)')
    def quitar_coautor(self, request, pk=None, autor_id=None):
        articulo = self.get_object()
        autor = get_object_or_404(articulo.autores, id=autor_id)

        if autor.correo.lower() == articulo.autor_responsable.correo.lower():
            raise ValidationError({'detail': 'No se puede quitar al autor responsable.'})
        if not articulo.evento.postulacion_abierta:
            raise ValidationError({'detail': 'La postulación de esta conferencia ya no está abierta.'})

        autor.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


    @extend_schema(
        methods=['GET'],
        summary='Consultar revisores asignados',
        description='Solo con rol activo de comite. Devuelve las asignaciones registradas del articulo.',
        responses={200: AsignacionRevisionSerializer(many=True)},
    )
    @extend_schema(
        methods=['POST'],
        summary='Asignar revisores',
        description='Solo con rol activo de comite. La postulacion debe estar cerrada y se deben enviar '
                    'exactamente tres miembros del comite (se recomienda priorizar especialistas en la linea tematica), '
                    'que no sean autores ni coautores y que no tengan ya tres articulos asignados.',
        request=AsignarRevisoresSerializer,
        responses={201: AsignacionRevisionSerializer(many=True)},
    )
    @action(detail=True, methods=['get', 'post'], url_path='revisores')
    def revisores(self, request, pk=None):
        articulo = self.get_object()

        # Quien es autor o coautor no puede ver ni elegir a sus propios jurados
        correos_autores = {autor.correo.lower() for autor in articulo.autores.all()}
        if request.user.id == articulo.autor_responsable_id or request.user.correo.lower() in correos_autores:
            raise PermissionDenied('No puedes ver ni asignar los revisores de un artículo del que eres autor o coautor.')

        if request.method == 'POST':
            contexto = {**self.get_serializer_context(), 'articulo': articulo}
            serializer = AsignarRevisoresSerializer(data=request.data, context=contexto)
            serializer.is_valid(raise_exception=True)
            revisores = serializer.validated_data['revisores']

            with transaction.atomic():
                # Comparte el bloqueo con los votos para no cambiar revisores durante un aval.
                Articulo.objects.select_for_update().get(pk=articulo.pk)
                actuales = {
                    asignacion.revisor_id: asignacion
                    for asignacion in articulo.asignaciones_revision.select_for_update()
                }
                ids = {revisor.id for revisor in revisores}
                try:
                    # Las rechazadas se conservan para que el comite vea quien rechazo y por que (HU-74)
                    articulo.asignaciones_revision.exclude(revisor_id__in=ids).exclude(
                        estado=AsignacionRevision.Estado.RECHAZADA).delete()
                except ProtectedError:
                    raise ValidationError({'detail': 'No se puede quitar un revisor que ya evaluo el articulo.'})
                nuevas = []
                for revisor in revisores:
                    if revisor.id not in actuales:
                        nuevas.append(AsignacionRevision.objects.create(articulo=articulo, revisor=revisor))
                        
                if articulo.estado == Articulo.Estado.POSTULADO:  # Con los tres revisores asignados empieza la revision
                    articulo.estado = Articulo.Estado.EN_REVISION
                    articulo.save(update_fields=['estado', 'actualizado'])

            # Se avisa solo a los revisores nuevos, cuando la asignacion ya quedo guardada
            for asignacion in nuevas:
                enviar_correo_asignacion(asignacion)

            asignaciones = articulo.asignaciones_revision.select_related('revisor').order_by('creado', 'id')
            return Response(AsignacionRevisionSerializer(asignaciones, many=True).data, status=status.HTTP_201_CREATED)

        asignaciones = articulo.asignaciones_revision.select_related('revisor').order_by('creado', 'id')
        return Response(AsignacionRevisionSerializer(asignaciones, many=True).data)


    @extend_schema(summary='Reemplazar el PDF inicial',
        description='Solo el autor responsable, dentro del plazo de postulación. Guarda una versión nueva; '
        'la anterior se conserva en el historial.')
    @action(detail=True, methods=['patch'], url_path='reemplazar-pdf', serializer_class=ReemplazoPdfSerializer,
            parser_classes=[MultiPartParser])
    def reemplazar_pdf(self, request, pk=None):
        articulo = self.get_object()
        contexto = {**self.get_serializer_context(), 'articulo': articulo}
        serializer = self.get_serializer(data=request.data, context=contexto)
        serializer.is_valid(raise_exception=True)
        serializer.save(articulo=articulo, tipo=VersionArticulo.Tipo.INICIAL)
        return Response(serializer.data)

    def partial_update(self, request, *args, **kwargs):
        articulo = self.get_object()
        if not articulo.evento.postulacion_abierta:
            raise ValidationError({'detail': 'La postulación de esta conferencia ya no está abierta; el artículo no se puede modificar.'})
        serializer = self.get_serializer(articulo, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


