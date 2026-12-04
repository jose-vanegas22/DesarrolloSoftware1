from datetime import datetime, timedelta
from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError
from apps.articulos.models import Articulo
from .models import DURACION_PONENCIA, Ponencia, Sesion


# Un autor no puede presentar dos ponencias a la misma hora, aunque sea en otra sala
def autor_ocupado(articulo, fecha, inicio, fin, excluir_sesion=None):
    correos = {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}
    cruces = Ponencia.objects.filter(sesion__fecha=fecha, hora_inicio__lt=fin, hora_fin__gt=inicio).filter(
        Q(articulo__autor_responsable__correo__in=correos) | Q(articulo__autores__correo__in=correos)
    )
    if excluir_sesion:
        cruces = cruces.exclude(sesion=excluir_sesion)
    return cruces.exists()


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

    ocupados = set(sesion.ponencias.values_list('hora_inicio', flat=True))
    inicio = datetime.combine(sesion.fecha, sesion.hora_inicio)
    fin_sesion = datetime.combine(sesion.fecha, sesion.hora_fin)
    hay_cupo = False

    # Recorre la sesion de 45 en 45 minutos y toma el primer espacio libre
    while inicio + timedelta(minutes=DURACION_PONENCIA) <= fin_sesion:
        fin = inicio + timedelta(minutes=DURACION_PONENCIA)
        if inicio.time() not in ocupados:
            hay_cupo = True
            if not autor_ocupado(articulo, sesion.fecha, inicio.time(), fin.time()):
                return Ponencia.objects.create(
                    sesion=sesion, articulo=articulo, hora_inicio=inicio.time(), hora_fin=fin.time(),
                )
        inicio = fin


    if hay_cupo:
        raise ValidationError({'articulo': 'Un autor de este artículo ya presenta a esa hora en otra sesión.'})
    raise ValidationError({'articulo': 'La sesión no tiene cupo para más ponencias.'})




# HU-25: al cambiar el horario o la fecha, las ponencias se ubican seguidas desde el nuevo inicio, en el mismo orden
def reubicar_ponencias(sesion):
    inicio = datetime.combine(sesion.fecha, sesion.hora_inicio)
    for ponencia in sesion.ponencias.order_by('hora_inicio'):
        fin = inicio + timedelta(minutes=DURACION_PONENCIA)
        # Las demas ponencias de esta misma sesion tambien se estan moviendo, por eso no se comparan
        if autor_ocupado(ponencia.articulo, sesion.fecha, inicio.time(), fin.time(), excluir_sesion=sesion):
            raise ValidationError({'detail': f'Con el nuevo horario, un autor de "{ponencia.articulo.titulo}" quedaría en dos ponencias a la vez.'})
        ponencia.hora_inicio, ponencia.hora_fin = inicio.time(), fin.time()
        ponencia.save(update_fields=['hora_inicio', 'hora_fin'])
        inicio = fin


# HU-25: mover es quitarla de su sesion y asignarla a la otra con las mismas reglas.
# Si la sesion destino no la acepta, la transaccion deshace todo y la ponencia queda donde estaba.
@transaction.atomic
def mover_ponencia(ponencia, destino):
    articulo = ponencia.articulo
    ponencia.delete()
    return asignar_ponencia(destino, articulo)