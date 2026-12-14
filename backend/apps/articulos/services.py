from datetime import timedelta
from django.db import transaction
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError
from apps.eventos.models import FechaLimite
from apps.usuarios.permissions import obtener_rol_activo
from .models import Articulo, AsignacionRevision, Revision, VersionArticulo
import logging
from smtplib import SMTPException
from django.conf import settings
from django.core.mail import send_mail


logger = logging.getLogger(__name__) # Se crea un logger para registrar errores y eventos importantes en el servicio de articulos.


# HU-18: el resultado se calcula solo cuando existen las tres evaluaciones.
@transaction.atomic
def calcular_resultado(articulo):
    # Se bloquea la misma fila que al registrar votos, hasta terminar la transaccion.
    articulo = Articulo.objects.select_for_update().get(pk=articulo.pk, activo=True)
    if articulo.estado != Articulo.Estado.EN_REVISION:
        return None

    decisiones = list(Revision.objects.filter(asignacion__articulo=articulo).values_list('decision', flat=True))
    if len(decisiones) != 3:  # Aunque dos coincidan, se espera la tercera evaluacion
        return None

    articulo.estado = (
        Articulo.Estado.ACEPTADO
        if decisiones.count(Revision.Decision.ACEPTAR) >= 2
        else Articulo.Estado.RECHAZADO
    )
    articulo.save(update_fields=['estado', 'actualizado'])
    # El correo sale cuando la transaccion termina bien, asi la decision ya quedo guardada
    transaction.on_commit(lambda: enviar_correo_decision(articulo))
    return articulo.estado





def validar_revisor(request, articulo):
    if obtener_rol_activo(request) != 'comite':
        raise PermissionDenied('Debes usar el rol de comité para evaluar.')
    asignacion = AsignacionRevision.objects.filter(articulo=articulo, revisor=request.user).first()
    if asignacion is None:
        raise PermissionDenied('No estás asignado como revisor de este artículo.')
    if articulo.autor_responsable_id == request.user.pk or articulo.autores.filter(correo__iexact=request.user.correo).exists():
        raise PermissionDenied('No puedes evaluar un artículo del que eres autor.')
    return asignacion


def validar_plazo_revision(articulo):
    fechas = dict(articulo.evento.fechas_limite.values_list('etapa', 'fecha'))
    ahora = timezone.now()
    cierre = fechas.get(FechaLimite.Etapa.POSTULACION)
    limite = fechas.get(FechaLimite.Etapa.REVISION)
    if not articulo.evento.activo or cierre is None or limite is None or not cierre < ahora <= limite:
        raise ValidationError('La conferencia no está dentro del plazo de revisión.')
    if articulo.estado not in (Articulo.Estado.POSTULADO, Articulo.Estado.EN_REVISION, Articulo.Estado.ACEPTADO, Articulo.Estado.RECHAZADO):
        raise ValidationError('El artículo no está en la etapa de evaluación inicial.')
    if not articulo.versiones.filter(tipo=VersionArticulo.Tipo.INICIAL).exists():
        raise ValidationError('El artículo no tiene PDF inicial para evaluar.')


@transaction.atomic
def registrar_revision(request, articulo, datos):
    # Serializa los votos del mismo artículo para calcular la mayoría sin perder votos concurrentes.
    articulo = Articulo.objects.select_for_update().select_related('evento').get(pk=articulo.pk, activo=True)
    asignacion = validar_revisor(request, articulo)
    if Revision.objects.filter(asignacion=asignacion).exists():
        raise ValidationError('Ya registraste una evaluación para este artículo.')
    validar_plazo_revision(articulo)
    if articulo.estado not in (Articulo.Estado.POSTULADO, Articulo.Estado.EN_REVISION):
        raise ValidationError('El artículo ya tiene un resultado de revisión.')
    if Revision.objects.filter(asignacion__articulo=articulo).count() >= 3:
        raise ValidationError('El artículo ya tiene las tres evaluaciones.')
    version = articulo.versiones.filter(tipo=VersionArticulo.Tipo.INICIAL).last()  # El PDF vigente que se evalua
    revision = Revision.objects.create(asignacion=asignacion, version=version, **datos)
    if articulo.estado == Articulo.Estado.POSTULADO:
        articulo.estado = Articulo.Estado.EN_REVISION
        articulo.save(update_fields=['estado', 'actualizado'])
    calcular_resultado(articulo)
    return revision



# HU-76: avisa al revisor que le asignaron un articulo. Solo lleva sus datos, nunca los de los otros revisores.
# Si el envio falla solo se registra el error: la asignacion ya quedo guardada.
def enviar_correo_asignacion(asignacion):
    articulo = asignacion.articulo
    revisor = asignacion.revisor
    fecha = articulo.evento.fechas_limite.filter(etapa=FechaLimite.Etapa.REVISION).first()
    limite = timezone.localtime(fecha.fecha).strftime('%d/%m/%Y %I:%M %p') if fecha else 'sin definir'

    mensaje = (
        f'Hola {revisor.nombres}, te asignaron un artículo para revisar en Conecta.\n\n'
        f'Artículo: {articulo.titulo}\n'
        f'Línea temática: {articulo.get_linea_tematica_display()}\n'
        f'Conferencia: {articulo.evento.nombre}\n'
        f'Fecha límite de revisión: {limite}\n\n'
        f'Ingresa al sistema para aceptar o rechazar la asignación: {settings.FRONTEND_URL}/login\n'
    )
    try:
        send_mail('Te asignaron un artículo para revisar', mensaje, None, [revisor.correo])
    except (SMTPException, OSError):
        logger.exception('No se pudo enviar el correo de asignación a %s', revisor.correo)



# HU-77: texto de la decision, siguiente paso y etapa cuya fecha limite se informa.
# Los avales de la version corregida y la final se agregan aqui con HU-62 y HU-63.
DECISIONES = {
    Articulo.Estado.ACEPTADO: (
        'fue aceptado en la revisión',
        'Entrega la versión corregida de tu artículo en el sistema.',
        FechaLimite.Etapa.VERSION_CORREGIDA,
    ),
    Articulo.Estado.RECHAZADO: (
        'no fue aceptado en la revisión',
        'El artículo no continúa en el proceso de esta conferencia.',
        None,
    ),
}


# Avisa a todos los autores la decision sobre su articulo. Nunca menciona a los revisores.
# Si el envio falla solo se registra el error: la decision ya quedo guardada.
def enviar_correo_decision(articulo):
    decision, siguiente_paso, etapa = DECISIONES[articulo.estado]
    correos = {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}

    mensaje = (
        f'Hola, el artículo "{articulo.titulo}" de la conferencia {articulo.evento.nombre} {decision}.\n\n'
        f'Siguiente paso: {siguiente_paso}\n'
    )
    fecha = articulo.evento.fechas_limite.filter(etapa=etapa).first() if etapa else None
    if fecha:
        mensaje += f'Fecha límite: {timezone.localtime(fecha.fecha):%d/%m/%Y %I:%M %p}\n'
    mensaje += f'\nPuedes ver las evaluaciones en: {settings.FRONTEND_URL}/articulos/{articulo.pk}\n'

    try:
        send_mail(f'Decisión sobre tu artículo "{articulo.titulo}"', mensaje, None, sorted(correos))
    except (SMTPException, OSError):
        logger.exception('No se pudo enviar el correo de decisión del artículo %s', articulo.pk)



# HU-28: resumen para el dashboard del autor. Solo usa los articulos del usuario que inicio sesion.
def resumen_autor(usuario):
    articulos = (
        Articulo.objects.filter(autor_responsable=usuario, activo=True)
        .select_related('evento')
        .prefetch_related('evento__fechas_limite', 'versiones')
    )
    ahora = timezone.now()

    totales = {estado: 0 for estado in Articulo.Estado.values}  # Todos los estados, aunque esten en cero
    pendientes = []
    for articulo in articulos:
        totales[articulo.estado] += 1

        tipos = {version.tipo for version in articulo.versiones.all()}
        if articulo.estado == Articulo.Estado.POSTULADO and VersionArticulo.Tipo.INICIAL not in tipos:
            accion, etapa = 'Subir el PDF inicial', FechaLimite.Etapa.POSTULACION
        elif articulo.estado == Articulo.Estado.ACEPTADO and VersionArticulo.Tipo.CORREGIDA not in tipos:
            accion, etapa = 'Entregar la versión corregida', FechaLimite.Etapa.VERSION_CORREGIDA
        # "Entregar la version final" se agrega cuando exista el estado de aval para presentacion (HU-62)
        else:
            continue

        fecha = next((f.fecha for f in articulo.evento.fechas_limite.all() if f.etapa == etapa), None)
        if fecha is None or fecha >= ahora:  # Si el plazo ya paso, la accion ya no se puede hacer
            pendientes.append({'articulo': articulo.pk, 'titulo': articulo.titulo, 'accion': accion, 'fecha_limite': fecha})

    pendientes.sort(key=lambda p: (p['fecha_limite'] is None, p['fecha_limite'] or ahora))  # Primero lo mas urgente

    proximas = (
        FechaLimite.objects.filter(evento__articulos__in=articulos, fecha__gte=ahora)
        .select_related('evento').distinct().order_by('fecha')[:5]
    )
    return {
        'totales': totales,
        'pendientes': pendientes,
        'proximas_fechas': [
            {'conferencia': f.evento.nombre, 'etapa': f.get_etapa_display(), 'fecha': f.fecha} for f in proximas
        ],
    }


# HU-73: datos agrupados para los graficos del dashboard de administracion y comite.
# Solo cuenta los articulos activos de la conferencia elegida.
def graficos_conferencia(evento):
    articulos = Articulo.objects.filter(evento=evento, activo=True)

    por_estado = dict(articulos.order_by().values_list('estado').annotate(total=Count('pk')))
    por_linea = dict(articulos.order_by().values_list('linea_tematica').annotate(total=Count('pk')))

    # Postulaciones por dia, en la hora de Colombia, sin saltarse los dias sin postulaciones
    por_dia = dict(
        articulos.annotate(dia=TruncDate('creado', tzinfo=timezone.get_current_timezone()))
        .order_by().values_list('dia').annotate(total=Count('pk'))
    )
    dias = []
    if por_dia:
        dia, ultimo = min(por_dia), max(por_dia)
        while dia <= ultimo:
            dias.append({'fecha': dia.isoformat(), 'total': por_dia.get(dia, 0)})
            dia += timedelta(days=1)

    asignaciones = (
        AsignacionRevision.objects.filter(articulo__in=articulos)
        .values('revisor', 'revisor__nombres', 'revisor__apellidos')
        .annotate(asignadas=Count('pk'), completadas=Count('revision'))
        .order_by('revisor__nombres', 'revisor__apellidos')
    )

    return {
        'evento': {'id': evento.pk, 'nombre': evento.nombre},
        'por_estado': [
            {'estado': valor, 'texto': texto, 'total': por_estado.get(valor, 0)}
            for valor, texto in Articulo.Estado.choices
        ],
        'por_linea_tematica': [
            {'linea_tematica': valor, 'texto': texto, 'total': por_linea.get(valor, 0)}
            for valor, texto in Articulo.LineaTematica.choices
        ],
        'postulaciones_por_dia': dias,
        'evaluaciones_por_revisor': [
            {
                'revisor': fila['revisor'],
                'nombre': f"{fila['revisor__nombres']} {fila['revisor__apellidos']}".strip(),
                'completadas': fila['completadas'],
                'pendientes': fila['asignadas'] - fila['completadas'],
            }
            for fila in asignaciones
        ],
    }
