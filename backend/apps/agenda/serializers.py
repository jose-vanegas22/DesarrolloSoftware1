from datetime import datetime
from rest_framework import serializers
from .models import DURACION_PONENCIA, Ponencia, Sesion
from apps.articulos.models import Articulo




class PonenciaSerializer(serializers.ModelSerializer):
    titulo = serializers.CharField(source='articulo.titulo', read_only=True)

    class Meta:
        model = Ponencia
        fields = ['id', 'articulo', 'titulo', 'hora_inicio', 'hora_fin']
        read_only_fields = ['hora_inicio', 'hora_fin']  # La hora la calcula el sistema


class AsignarPonenciaSerializer(serializers.Serializer):
    articulo = serializers.PrimaryKeyRelatedField(queryset=Articulo.objects.filter(activo=True))  # Los deshabilitados no se pueden asignar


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
        evento, sala, fecha = attrs['evento'], attrs['sala'], attrs['fecha']
        inicio, fin = attrs['hora_inicio'], attrs['hora_fin']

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
        if cruce.exists():
            raise serializers.ValidationError({'sala': 'La sala ya tiene una sesión en ese horario.'})
        return attrs