from django.db import transaction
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
