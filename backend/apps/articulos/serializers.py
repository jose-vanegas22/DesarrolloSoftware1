from pypdf import PdfReader
from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers
from apps.eventos.models import FechaLimite
from apps.usuarios.models import Usuario
from apps.usuarios.permissions import obtener_rol_activo
from .models import MAX_ARTICULOS_POR_REVISOR, Articulo, AsignacionRevision, Autor, AvalCorreccion, DecisionVersionFinal, VersionArticulo, Revision
from .services import validar_revisor, validar_plazo_revision, correccion_vigente, version_final_vigente
from rest_framework.exceptions import APIException
from drf_spectacular.utils import extend_schema_field


# HU-63: aprobar o rechazar la version final; al rechazar el comentario es obligatorio.
class DecisionVersionFinalSerializer(serializers.ModelSerializer):
    class Meta:
        model = DecisionVersionFinal
        fields = ['id', 'decision', 'comentario', 'creado']
        read_only_fields = ['id', 'creado']

    def validate(self, attrs):
        if attrs['decision'] == DecisionVersionFinal.Decision.RECHAZAR and not attrs.get('comentario', '').strip():
            raise serializers.ValidationError({'comentario': 'Debes explicar por qué rechazas la versión final.'})
        return attrs

class AvalCorreccionSerializer(serializers.ModelSerializer):
    # El cliente indica el PDF que vio; el servicio exige que siga vigente.
    version = serializers.IntegerField(source='version_id', min_value=1)

    class Meta:
        model = AvalCorreccion
        fields = ['id', 'version', 'decision', 'comentarios', 'creado']
        read_only_fields = ['id', 'creado']


class CoautorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Autor
        fields = ['id', 'nombre', 'afiliacion', 'correo']


class AsignacionRevisionSerializer(serializers.ModelSerializer):
    revisor_nombre = serializers.CharField(source='revisor.nombres', read_only=True)
    revisor_apellidos = serializers.CharField(source='revisor.apellidos', read_only=True)
    revisor_correo = serializers.EmailField(source='revisor.correo', read_only=True)
    estado_nombre = serializers.CharField(source='get_estado_display', read_only=True)

    class Meta:
        model = AsignacionRevision
        fields = ['id', 'revisor', 'revisor_nombre', 'revisor_apellidos', 'revisor_correo', 'estado', 'estado_nombre',
                  'motivo_rechazo', 'respondido', 'creado']
        read_only_fields = fields


# HU-74: respuesta del revisor a su asignacion; al rechazar el motivo es obligatorio.
class RespuestaAsignacionSerializer(serializers.Serializer):
    respuesta = serializers.ChoiceField(choices=['aceptar', 'rechazar'])
    motivo = serializers.CharField(required=False, allow_blank=True)

    def validate(self, attrs):
        if attrs['respuesta'] == 'rechazar' and not attrs.get('motivo', '').strip():
            raise serializers.ValidationError({'motivo': 'Indica el motivo por el que rechazas la asignación.'})
        return attrs


class AsignarRevisoresSerializer(serializers.Serializer):
    revisores = serializers.PrimaryKeyRelatedField(queryset=Usuario.objects.all(), many=True)

    def validate_revisores(self, revisores):
        articulo = self.context['articulo']

        fecha_postulacion = articulo.evento.fechas_limite.filter(etapa=FechaLimite.Etapa.POSTULACION).first()
        if fecha_postulacion is None:
            raise serializers.ValidationError('El evento no tiene configurada la fecha limite de postulacion.')
        if timezone.now() <= fecha_postulacion.fecha:
            raise serializers.ValidationError('La postulacion aun no ha terminado.')

        if len(revisores) != 3:
            raise serializers.ValidationError('Se deben asignar exactamente tres revisores.')

        ids = [revisor.id for revisor in revisores]
        if len(set(ids)) != 3:
            raise serializers.ValidationError('Los tres revisores deben ser diferentes.')

        correos_autores = {articulo.autor_responsable.correo.lower().strip()}
        correos_autores.update(autor.correo.lower().strip() for autor in articulo.autores.all())

        for revisor in revisores:
            if not revisor.activo:
                raise serializers.ValidationError(f'{revisor} está desactivado y no puede ser revisor.')

            if not revisor.es_comite:
                raise serializers.ValidationError(
                    f'{revisor} no pertenece al comite cientifico.'
                )
            if revisor.id == articulo.autor_responsable_id or revisor.correo.lower().strip() in correos_autores:
                raise serializers.ValidationError(
                    f'{revisor} es autor o coautor del articulo y no puede revisarlo.'
                )
        
            # HU-74: quien rechazo este articulo no se vuelve a asignar, y lo rechazado no cuenta en su carga
            if AsignacionRevision.objects.filter(articulo=articulo, revisor=revisor, estado=AsignacionRevision.Estado.RECHAZADA).exists():
                raise serializers.ValidationError(f'{revisor} ya rechazó la revisión de este artículo.')
            asignados = (AsignacionRevision.objects.filter(revisor=revisor).exclude(articulo=articulo)
                         .exclude(estado=AsignacionRevision.Estado.RECHAZADA).count())
            if asignados >= MAX_ARTICULOS_POR_REVISOR:
                raise serializers.ValidationError(
                    f'{revisor} ya tiene el maximo de {MAX_ARTICULOS_POR_REVISOR} articulos asignados.'
                )

        return revisores


class ArticuloSerializer(serializers.ModelSerializer):
    afiliacion = serializers.CharField(max_length=200, write_only=True) # Campo adicional para capturar la afiliación del autor responsable al crear un artículo
    coautores = CoautorSerializer(many=True, required=False, write_only=True)

    class Meta:
        model = Articulo
        fields = ['id', 'evento', 'evento_nombre', 'titulo', 'resumen', 'palabras_clave', 'linea_tematica', 'linea_tematica_nombre', 'afiliacion', 'coautores', 'estado', 'estado_nombre', 'creado']
        read_only_fields = ['estado', 'creado'] # Evita que el estado y la fecha de creación sean modificables por el usuario

    # Nos permite rechazar el evento si esta inactiva, si no tiene fecha de postulacion configurada o si ya vencio
    def validate_evento(self, evento):
        if not evento.postulacion_abierta:
            raise serializers.ValidationError('La postulación de esta conferencia no está abierta.')
        return evento

    def validate_coautores(self, coautores):
        correos = {self.context['request'].user.correo.lower()}
        for coautor in coautores:
            correo = coautor['correo'].lower()
            if correo in correos:
                raise serializers.ValidationError('No puedes repetir el correo de un autor.')
            correos.add(correo)
        return coautores

    evento_nombre = serializers.CharField(source='evento.nombre', read_only=True) # Permite mostrar el nombre del evento en la respuesta del serializer, sin necesidad de hacer otra consulta a la base de datos.
    linea_tematica_nombre = serializers.CharField(source='get_linea_tematica_display', read_only=True)
    estado_nombre = serializers.CharField(source='get_estado_display', read_only=True)
    

    # Guarda el articulo y al autor responsable
    @transaction.atomic # Agrupa las operaciones en una sola transaccion, si falla el registro del autor responsable tambien el del articulo
    def create(self, validated_data):
        afiliacion = validated_data.pop('afiliacion') # Saca afiliacion para que no se guarde en articulo porque no tiene ese campo en su tabla
        coautores = validated_data.pop('coautores', [])
        usuario = self.context['request'].user # Obtiene el usuario autenticado por JWT

        articulo = Articulo.objects.create(autor_responsable=usuario, **validated_data) # Crea la fila en la tabla articulo
        Autor.objects.create(
            articulo=articulo,
            nombre=f'{usuario.nombres} {usuario.apellidos}',
            afiliacion=afiliacion,
            correo=usuario.correo,
        )
        for coautor in coautores:
            Autor.objects.create(articulo=articulo, **coautor)

        return articulo



class ArticuloDetalleSerializer(ArticuloSerializer):
    autores = serializers.SerializerMethodField()
    fecha_pdf = serializers.SerializerMethodField()
    version_corregida_vigente = serializers.SerializerMethodField()
    tiene_version_final = serializers.SerializerMethodField()
    decision_final = serializers.SerializerMethodField()
    mi_asignacion = serializers.SerializerMethodField()
    postulacion_abierta = serializers.BooleanField(source='evento.postulacion_abierta', read_only=True)
    evaluacion = serializers.SerializerMethodField()


    class Meta(ArticuloSerializer.Meta):
        fields = ArticuloSerializer.Meta.fields + ['autores', 'fecha_pdf', 'version_corregida_vigente', 'tiene_version_final', 'decision_final', 'mi_asignacion', 'postulacion_abierta', 'evaluacion']

    # HU-74: la asignacion del revisor que consulta, para que acepte o rechace desde el detalle
    @extend_schema_field(AsignacionRevisionSerializer(allow_null=True))
    def get_mi_asignacion(self, articulo):
        request = self.context['request']
        if obtener_rol_activo(request) != 'comite':
            return None
        asignacion = articulo.asignaciones_revision.filter(revisor=request.user).first()
        return AsignacionRevisionSerializer(asignacion).data if asignacion else None

    @extend_schema_field(serializers.DictField())
    def get_evaluacion(self, articulo):
        # Solo se expone la evaluación propia; no las decisiones de otros revisores.
        try:
            asignacion = validar_revisor(self.context['request'], articulo)
            revision = Revision.objects.filter(asignacion=asignacion).first()
            if revision:
                return {'puede_evaluar': False, 'motivo': 'Ya registraste tu evaluación.', 'revision': RevisionSerializer(revision).data}
            validar_plazo_revision(articulo)
        except APIException as error:
            # ValidationError guarda sus mensajes en una lista: se toma el texto, no la lista
            detalle = error.detail[0] if isinstance(error.detail, list) else error.detail
            return {'puede_evaluar': False, 'motivo': str(detalle), 'revision': None}
        return {'puede_evaluar': True, 'motivo': '', 'revision': None}

    @extend_schema_field(CoautorSerializer(many=True))
    def get_autores(self, articulo):
        return CoautorSerializer(articulo.autores.order_by('id'), many=True).data

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_version_corregida_vigente(self, articulo):
        version = correccion_vigente(articulo)
        return version.pk if version else None

    # HU-21: la pantalla del autor lo usa para no ofrecer de nuevo la entrega final.
    # HU-63: si el comite la rechazo, el autor puede entregarla otra vez.
    def get_tiene_version_final(self, articulo) -> bool:
        final = version_final_vigente(articulo)
        return bool(final) and not DecisionVersionFinal.objects.filter(
            version=final, decision=DecisionVersionFinal.Decision.RECHAZAR,
        ).exists()

    # HU-63: decision sobre la ultima version final, para que el autor vea el resultado y el comentario
    @extend_schema_field(DecisionVersionFinalSerializer(allow_null=True))
    def get_decision_final(self, articulo):
        decision = DecisionVersionFinal.objects.filter(version=version_final_vigente(articulo)).first()
        return DecisionVersionFinalSerializer(decision).data if decision else None

    @extend_schema_field(serializers.DateTimeField(allow_null=True))
    def get_fecha_pdf(self, articulo):
        version = articulo.versiones.filter(tipo=VersionArticulo.Tipo.INICIAL).last()
        return serializers.DateTimeField().to_representation(version.creado) if version else None


# Edicion de un articulo: solo los datos que el autor puede corregir
class ArticuloEdicionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Articulo
        fields = ['titulo', 'resumen', 'palabras_clave', 'linea_tematica']


# Se agrego para subir los PDF de los articulos, valida que sea PDF y que no supere el tamaño maximo
class PdfArticuloSerializer(serializers.ModelSerializer):
    class Meta:
        model = VersionArticulo
        fields = ['id', 'tipo', 'archivo', 'creado']
        read_only_fields = ['tipo', 'creado']
        extra_kwargs = {'archivo': {'write_only': True}}

    def validate_archivo(self, archivo):
        if archivo.size > settings.TAMANO_MAXIMO_PDF_MB * 1024 * 1024:
            raise serializers.ValidationError(f'El PDF no puede superar {settings.TAMANO_MAXIMO_PDF_MB} MB.')

        archivo.seek(0)
        es_pdf = archivo.name.lower().endswith('.pdf') and archivo.read(5) == b'%PDF-'
        archivo.seek(0)
        if not es_pdf:
            raise serializers.ValidationError('Solo se permiten archivos PDF.')
        return archivo


class VersionCorregidaSerializer(PdfArticuloSerializer):
    def validate_archivo(self, archivo):
        archivo = super().validate_archivo(archivo)
        try:
            lector = PdfReader(archivo, strict=True)
            lector.trailer.raw_get('/Root')
            if not lector.is_encrypted:
                lector.root_object['/Pages']
        except Exception as error:
            # Un documento malformado puede producir distintos errores en el lector.
            raise serializers.ValidationError('El archivo no tiene una estructura PDF valida.') from error
        finally:
            archivo.seek(0)
        return archivo


class VersionFinalSerializer(VersionCorregidaSerializer):
    cesion_copyright = serializers.FileField(required=True, write_only=True)

    class Meta(VersionCorregidaSerializer.Meta):
        fields = [*VersionCorregidaSerializer.Meta.fields, 'cesion_copyright']

    def validate_cesion_copyright(self, archivo):
        return self.validate_archivo(archivo)


class VersionArticuloSerializer(PdfArticuloSerializer):
    def validate(self, attrs):
        articulo = self.context['articulo']
        if not articulo.evento.postulacion_abierta:
            raise serializers.ValidationError('La postulación de esta conferencia no está abierta.')
        if articulo.versiones.filter(tipo=VersionArticulo.Tipo.INICIAL).exists():
            raise serializers.ValidationError('Este artículo ya tiene un PDF inicial.')
        return attrs


class RevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Revision
        fields = ['id', 'decision', 'comentarios', 'creado']
        read_only_fields = ['id', 'creado']


# Reemplazo del PDF inicial: misma validacion del archivo, pero exige que ya exista un PDF
class ReemplazoPdfSerializer(VersionArticuloSerializer):
    def validate(self, attrs):
        articulo = self.context['articulo']
        if not articulo.evento.postulacion_abierta:
            raise serializers.ValidationError('La postulación de esta conferencia no está abierta.')
        if not articulo.versiones.filter(tipo=VersionArticulo.Tipo.INICIAL).exists():
            raise serializers.ValidationError('El artículo todavía no tiene un PDF inicial; primero debe subirlo.')
        return attrs

