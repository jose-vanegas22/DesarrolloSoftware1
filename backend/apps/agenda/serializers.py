from datetime import datetime
from rest_framework import serializers
from .models import DURACION_PONENCIA, Ponencia, Sesion
from apps.articulos.models import Articulo
from django.db import transaction
from .services import avisar_cambios_de_sesion, datos_ponencia, reubicar_ponencias




class PonenciaSerializer(serializers.ModelSerializer):
    titulo = serializers.CharField(source='articulo.titulo', read_only=True)

    class Meta:
        model = Ponencia
        fields = ['id', 'articulo', 'titulo', 'hora_inicio', 'hora_fin']
        read_only_fields = ['hora_inicio', 'hora_fin']  # La hora la calcula el sistema


class AsignarPonenciaSerializer(serializers.Serializer):
    articulo = serializers.PrimaryKeyRelatedField(queryset=Articulo.objects.filter(activo=True))  # Los deshabilitados no se pueden asignar

class MoverPonenciaSerializer(serializers.Serializer):
    sesion = serializers.PrimaryKeyRelatedField(queryset=Sesion.objects.all())


class GuardarAsignacionPropuestaSerializer(serializers.Serializer):
    articulo = serializers.PrimaryKeyRelatedField(queryset=Articulo.objects.filter(activo=True))
    sesion = serializers.PrimaryKeyRelatedField(queryset=Sesion.objects.all())


class GuardarPropuestaSerializer(serializers.Serializer):
    asignaciones = GuardarAsignacionPropuestaSerializer(many=True)



class ArticuloPorAsignarSerializer(serializers.ModelSerializer):
    linea_tematica_nombre = serializers.CharField(source='get_linea_tematica_display', read_only=True)

    class Meta:
        model = Articulo
        fields = ['id', 'titulo', 'linea_tematica', 'linea_tematica_nombre']


class SesionSerializer(serializers.ModelSerializer):
    sala_nombre = serializers.CharField(source='sala.nombre', read_only=True)
    linea_tematica_nombre = serializers.CharField(source='get_linea_tematica_display', read_only=True)
    ponencias = PonenciaSerializer(many=True, read_only=True)

    class Meta:
        model = Sesion
        fields = ['id', 'evento', 'fecha', 'hora_inicio', 'hora_fin', 'sala', 'sala_nombre',
                  'linea_tematica', 'linea_tematica_nombre', 'ponencias']

    def validate(self, attrs):
        # Al editar puede llegar solo una parte de los datos: lo que falta se toma de la sesion actual
        actual = lambda campo: attrs.get(campo, getattr(self.instance, campo, None))
        evento, sala, fecha = actual('evento'), actual('sala'), actual('fecha')
        inicio, fin = actual('hora_inicio'), actual('hora_fin')

        if self.instance and evento != self.instance.evento:
            raise serializers.ValidationError({'evento': 'Una sesión no puede cambiar de conferencia.'})
        if not evento.fecha_inicio <= fecha <= evento.fecha_fin:
            raise serializers.ValidationError({'fecha': 'La fecha debe estar dentro de las fechas de la conferencia.'})
        if fin <= inicio:
            raise serializers.ValidationError({'hora_fin': 'La hora de fin debe ser posterior a la de inicio.'})

        minutos = (datetime.combine(fecha, fin) - datetime.combine(fecha, inicio)).total_seconds() // 60
        if minutos % DURACION_PONENCIA:
            raise serializers.ValidationError({'hora_fin': f'La duración debe ser múltiplo de {DURACION_PONENCIA} minutos.'})

        if not sala.activo:
            raise serializers.ValidationError({'sala': 'La sala está desactivada.'})

        # Se cruzan si una empieza antes de que la otra termine. Las salas son de todo el sistema,
        # por eso se revisan las sesiones de cualquier conferencia.
        cruce = Sesion.objects.filter(sala=sala, fecha=fecha, hora_inicio__lt=fin, hora_fin__gt=inicio)
        if self.instance:
            cruce = cruce.exclude(pk=self.instance.pk)  # Al editar, la sesion no choca consigo misma
        if cruce.exists():
            raise serializers.ValidationError({'sala': 'La sala ya tiene una sesión en ese horario.'})

        if self.instance:
            ponencias = self.instance.ponencias.count()
            if minutos // DURACION_PONENCIA < ponencias:
                raise serializers.ValidationError({'hora_fin': f'El horario no alcanza para las {ponencias} ponencias asignadas.'})
            if ponencias and actual('linea_tematica') != self.instance.linea_tematica:
                raise serializers.ValidationError({'linea_tematica': 'No se puede cambiar la línea temática de una sesión con ponencias.'})
        return attrs

    @transaction.atomic
    def update(self, instance, validated_data):
        # Como estaban las ponencias antes del cambio, para avisar a sus autores (HU-32)
        antes = {ponencia.pk: datos_ponencia(ponencia) for ponencia in instance.ponencias.select_related('sesion__sala')}
        sesion = super().update(instance, validated_data)
        reubicar_ponencias(sesion)  # Si cambio el horario o la fecha, las ponencias se corren con la sesion
        avisar_cambios_de_sesion(sesion, antes)
        return sesion



    
# HU-26: lo que se muestra al consultar la agenda. Solo nombres de autores, nunca correos.
class PonenciaAgendaSerializer(serializers.ModelSerializer):
    titulo = serializers.CharField(source='articulo.titulo')
    autores = serializers.SerializerMethodField()

    class Meta:
        model = Ponencia
        fields = ['id', 'titulo', 'autores', 'hora_inicio', 'hora_fin']

    def get_autores(self, ponencia) -> list[str]:
        return [autor.nombre for autor in ponencia.articulo.autores.all()]


class SesionAgendaSerializer(serializers.ModelSerializer):
    sala_nombre = serializers.CharField(source='sala.nombre')
    linea_tematica_nombre = serializers.CharField(source='get_linea_tematica_display')
    ponencias = PonenciaAgendaSerializer(many=True)

    class Meta:
        model = Sesion
        fields = ['id', 'fecha', 'hora_inicio', 'hora_fin', 'sala', 'sala_nombre',
                  'linea_tematica', 'linea_tematica_nombre', 'ponencias']