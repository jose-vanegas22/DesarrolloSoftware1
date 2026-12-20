from datetime import datetime, timedelta
from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import ValidationError
from apps.articulos.models import Articulo
from .models import DURACION_PONENCIA, Ponencia, Sesion
import logging
from smtplib import SMTPException
from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


# Un autor no puede presentar dos ponencias a la misma hora, aunque sea en otra sala
def autor_ocupado(articulo, fecha, inicio, fin, excluir_sesion=None):
    correos = {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}
    cruces = Ponencia.objects.filter(sesion__fecha=fecha, hora_inicio__lt=fin, hora_fin__gt=inicio).filter(
        Q(articulo__autor_responsable__correo__in=correos) | Q(articulo__autores__correo__in=correos)
    )
    if excluir_sesion:
        cruces = cruces.exclude(sesion=excluir_sesion)
    return cruces.exists()


def correos_articulo(articulo):
    return {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}


# HU-49: calcula una propuesta sin guardar. Recorre sesiones de la misma linea y asigna el primer bloque libre de 45 min.
def calcular_propuesta(evento):
    articulos = list(
        Articulo.objects.filter(
            evento=evento, activo=True, estado=Articulo.Estado.APROBADO_PUBLICACION, ponencia__isnull=True,
        ).select_related('autor_responsable').prefetch_related('autores').order_by('creado', 'id')
    )
    sesiones = list(
        Sesion.objects.filter(evento=evento).select_related('sala')
        .prefetch_related('ponencias__articulo__autores', 'ponencias__articulo__autor_responsable')
        .order_by('fecha', 'hora_inicio', 'sala__nombre', 'id')
    )

    # Horas de inicio ya ocupadas por sesion (incluye ponencias ya guardadas).
    ocupados_sesion = {sesion.id: {p.hora_inicio for p in sesion.ponencias.all()} for sesion in sesiones}
    # Ocupaciones por autor para evitar cruces entre sesiones (incluye ponencias ya guardadas y las propuestas).
    ocupados_autor = {}
    for sesion in sesiones:
        for ponencia in sesion.ponencias.all():
            for correo in correos_articulo(ponencia.articulo):
                ocupados_autor.setdefault(correo, []).append((sesion.fecha, ponencia.hora_inicio, ponencia.hora_fin))

    asignaciones = []
    no_asignados = []

    for articulo in articulos:
        asignada = False
        sesiones_linea = [sesion for sesion in sesiones if sesion.linea_tematica == articulo.linea_tematica]
        if not sesiones_linea:
            no_asignados.append({
                'articulo': articulo,
                'motivo': 'No hay sesiones de su linea tematica en la conferencia.',
            })
            continue

        motivo = 'No hay cupo disponible en las sesiones de su linea tematica.'
        correos = correos_articulo(articulo)
        for sesion in sesiones_linea:
            inicio = datetime.combine(sesion.fecha, sesion.hora_inicio)
            fin_sesion = datetime.combine(sesion.fecha, sesion.hora_fin)
            while inicio + timedelta(minutes=DURACION_PONENCIA) <= fin_sesion:
                fin = inicio + timedelta(minutes=DURACION_PONENCIA)
                hora_inicio = inicio.time()
                hora_fin = fin.time()
                if hora_inicio not in ocupados_sesion[sesion.id]:
                    conflicto = any(
                        fecha == sesion.fecha and hora_inicio < fin_ocupada and hora_fin > inicio_ocupada
                        for correo in correos
                        for fecha, inicio_ocupada, fin_ocupada in ocupados_autor.get(correo, [])
                    )
                    if conflicto:
                        motivo = 'Un autor del articulo ya tiene una ponencia en ese horario.'
                    else:
                        ocupados_sesion[sesion.id].add(hora_inicio)
                        for correo in correos:
                            ocupados_autor.setdefault(correo, []).append((sesion.fecha, hora_inicio, hora_fin))
                        asignaciones.append({
                            'articulo': articulo,
                            'sesion': sesion,
                            'hora_inicio': hora_inicio,
                            'hora_fin': hora_fin,
                        })
                        asignada = True
                        break
                inicio = fin
            if asignada:
                break

        if not asignada:
            no_asignados.append({'articulo': articulo, 'motivo': motivo})

    return {'asignaciones': asignaciones, 'no_asignados': no_asignados}


# HU-49: guarda una propuesta aceptada. Revalida cada asignacion con las mismas reglas antes de crear la ponencia.
@transaction.atomic
def guardar_propuesta(evento, asignaciones):
    creadas = []
    for item in asignaciones:
        sesion = item['sesion']
        articulo = item['articulo']
        if sesion.evento_id != evento.id:
            raise ValidationError({'sesion': f'La sesion {sesion.id} no pertenece a esta conferencia.'})
        if articulo.evento_id != evento.id:
            raise ValidationError({'articulo': f'El articulo {articulo.id} no pertenece a esta conferencia.'})
        creadas.append(asignar_ponencia(sesion, articulo))
    return creadas


# HU-23: ubica el articulo en el primer espacio libre de 45 minutos de la sesion.
@transaction.atomic
def asignar_ponencia(sesion, articulo):
    sesion = Sesion.objects.select_for_update().get(pk=sesion.pk)  # Evita que dos personas llenen el mismo espacio a la vez

    if articulo.evento_id != sesion.evento_id:
        raise ValidationError({'articulo': 'El artículo no pertenece a la conferencia de esta sesión.'})
    # Solo entra a la agenda el articulo con la version final aprobada (HU-63)
    if articulo.estado != Articulo.Estado.APROBADO_PUBLICACION:
        raise ValidationError({'articulo': 'Solo se pueden asignar artículos aprobados para publicación.'})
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
    articulo, evento = ponencia.articulo, ponencia.sesion.evento
    antes = datos_ponencia(ponencia)
    ponencia.delete()
    nueva = asignar_ponencia(destino, articulo)
    despues = datos_ponencia(nueva)
    transaction.on_commit(lambda: avisar_cambio_agenda(articulo, evento, antes, despues))  # HU-32
    return nueva




# HU-32: fecha, horario y sala de una ponencia, para comparar como estaba y como quedo
def datos_ponencia(ponencia):
    return {
        'fecha': ponencia.sesion.fecha,
        'hora_inicio': ponencia.hora_inicio,
        'hora_fin': ponencia.hora_fin,
        'sala': ponencia.sesion.sala.nombre,
    }


def texto_horario(datos):
    return f"{datos['fecha']:%d/%m/%Y}, de {datos['hora_inicio']:%H:%M} a {datos['hora_fin']:%H:%M}, en {datos['sala']}"


# HU-32: avisa a todos los autores que cambio su ponencia. Sin "despues", la ponencia se retiro de la agenda.
# Solo si la agenda esta publicada; si el envio falla solo se registra el error, el cambio ya quedo guardado.
def avisar_cambio_agenda(articulo, evento, antes, despues=None):
    if not evento.agenda_publicada or antes == despues:
        return

    correos = {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}
    if despues:
        cambio = f'Antes: {texto_horario(antes)}\nAhora: {texto_horario(despues)}\n'
    else:
        cambio = f'Estaba programada el {texto_horario(antes)}, y se retiró de la agenda.\n'
    mensaje = (
        f'Hola, cambió la programación de la ponencia del artículo "{articulo.titulo}" '
        f'en la conferencia {evento.nombre}.\n\n{cambio}\n'
        f'Consulta la agenda en: {settings.FRONTEND_URL}/conferencias/{evento.pk}/agenda\n'
    )
    try:
        send_mail(f'Cambio en la agenda: "{articulo.titulo}"', mensaje, None, sorted(correos))
    except (SMTPException, OSError):
        logger.exception('No se pudo enviar el correo de cambio de agenda del artículo %s', articulo.pk)


# HU-32: despues de editar una sesion, avisa por cada ponencia comparando con como estaba
def avisar_cambios_de_sesion(sesion, antes):
    for ponencia in sesion.ponencias.select_related('articulo', 'sesion__sala', 'sesion__evento'):
        despues = datos_ponencia(ponencia)
        transaction.on_commit(
            lambda p=ponencia, a=antes[ponencia.pk], d=despues: avisar_cambio_agenda(p.articulo, p.sesion.evento, a, d)
        )
