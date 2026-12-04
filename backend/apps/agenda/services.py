from datetime import datetime, timedelta
from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError
from apps.articulos.models import Articulo
from .models import DURACION_PONENCIA, Ponencia, Sesion


# HU-23: ubica el articulo en el primer espacio libre de 45 minutos de la sesion.
@transaction.atomic
def asignar_ponencia(sesion, articulo):
    sesion = Sesion.objects.select_for_update().get(pk=sesion.pk)  # Evita que dos personas llenen el mismo espacio a la vez

    if articulo.evento_id != sesion.evento_id:
        raise ValidationError({'articulo': 'El artículo no pertenece a la conferencia de esta sesión.'})
    # Cuando exista el aval para presentacion (HU-62), este es el estado que se debe exigir
    if articulo.estado != Articulo.Estado.ACEPTADO:
        raise ValidationError({'articulo': 'Solo se pueden asignar artículos aceptados.'})
    if articulo.linea_tematica != sesion.linea_tematica:
        raise ValidationError({'articulo': 'El artículo no es de la línea temática de la sesión.'})
    if Ponencia.objects.filter(articulo=articulo).exists():
        raise ValidationError({'articulo': 'El artículo ya está en la agenda.'})

    correos = {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}
    ocupados = set(sesion.ponencias.values_list('hora_inicio', flat=True))
    inicio = datetime.combine(sesion.fecha, sesion.hora_inicio)
    fin_sesion = datetime.combine(sesion.fecha, sesion.hora_fin)
    hay_cupo = False

    # Recorre la sesion de 45 en 45 minutos y toma el primer espacio libre
    while inicio + timedelta(minutes=DURACION_PONENCIA) <= fin_sesion:
        fin = inicio + timedelta(minutes=DURACION_PONENCIA)
        if inicio.time() not in ocupados:
            hay_cupo = True
            # Un autor no puede presentar dos ponencias a la misma hora, aunque sea en otra sala
            cruce_autor = Ponencia.objects.filter(
                sesion__fecha=sesion.fecha, hora_inicio__lt=fin.time(), hora_fin__gt=inicio.time(),
            ).filter(Q(articulo__autor_responsable__correo__in=correos) | Q(articulo__autores__correo__in=correos))
            if not cruce_autor.exists():
                return Ponencia.objects.create(
                    sesion=sesion, articulo=articulo, hora_inicio=inicio.time(), hora_fin=fin.time(),
                )
        inicio = fin

    if hay_cupo:
        raise ValidationError({'articulo': 'Un autor de este artículo ya presenta a esa hora en otra sesión.'})
    raise ValidationError({'articulo': 'La sesión no tiene cupo para más ponencias.'})