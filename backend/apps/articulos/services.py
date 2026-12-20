from datetime import timedelta
from django.db import transaction
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from apps.eventos.models import FechaLimite
from apps.usuarios.permissions import es_gestor, obtener_rol_activo
from .models import Articulo, AsignacionRevision, AvalCorreccion, DecisionVersionFinal, Revision, VersionArticulo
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
    # HU-74: solo evalua quien acepto la asignacion
    if asignacion.estado == AsignacionRevision.Estado.RECHAZADA:
        raise PermissionDenied('Rechazaste la asignación de este artículo.')
    if asignacion.estado == AsignacionRevision.Estado.PENDIENTE:
        raise PermissionDenied('Debes aceptar la asignación antes de evaluar el artículo.')
    return asignacion


# HU-74: el revisor asignado acepta o rechaza su asignacion antes de la fecha limite de revision.
@transaction.atomic
def responder_asignacion(request, articulo, datos):
    asignacion = AsignacionRevision.objects.select_for_update().filter(articulo=articulo, revisor=request.user).first()
    if asignacion is None:
        raise PermissionDenied('No estás asignado como revisor de este artículo.')
    if asignacion.estado != AsignacionRevision.Estado.PENDIENTE:
        raise ValidationError('Ya respondiste esta asignación.')
    limite = articulo.evento.fechas_limite.filter(etapa=FechaLimite.Etapa.REVISION).first()
    if limite is None or timezone.now() >= limite.fecha:
        raise ValidationError('El plazo para responder la asignación ya terminó.')
    aceptar = datos['respuesta'] == 'aceptar'
    asignacion.estado = AsignacionRevision.Estado.ACEPTADA if aceptar else AsignacionRevision.Estado.RECHAZADA
    asignacion.motivo_rechazo = '' if aceptar else datos['motivo'].strip()
    asignacion.respondido = timezone.now()
    asignacion.save(update_fields=['estado', 'motivo_rechazo', 'respondido'])
    return asignacion


# HU-66: asignaciones del revisor que consulta, sin rechazadas ni articulos deshabilitados.
# Cada una queda como pendiente de aceptar, aceptada (sin evaluar) o evaluada.
def mis_revisiones(usuario):
    asignaciones = (
        AsignacionRevision.objects.filter(revisor=usuario, articulo__activo=True)
        .exclude(estado=AsignacionRevision.Estado.RECHAZADA)
        .select_related('articulo__evento', 'revision')
        .prefetch_related('articulo__evento__fechas_limite')
        .order_by('creado')
    )
    resultado = []
    for asignacion in asignaciones:
        articulo = asignacion.articulo
        if hasattr(asignacion, 'revision'):
            estado, estado_nombre = 'evaluada', 'Evaluada'
        else:
            estado, estado_nombre = asignacion.estado, asignacion.get_estado_display()
        limite = next((f.fecha for f in articulo.evento.fechas_limite.all() if f.etapa == FechaLimite.Etapa.REVISION), None)
        resultado.append({
            'asignacion': asignacion.pk, 'articulo': articulo.pk, 'titulo': articulo.titulo,
            'conferencia': articulo.evento.nombre, 'linea_tematica_nombre': articulo.get_linea_tematica_display(),
            'estado_articulo_nombre': articulo.get_estado_display(), 'estado': estado, 'estado_nombre': estado_nombre,
            'fecha_limite': limite,
        })
    return resultado


def correccion_vigente(articulo):
    return articulo.versiones.filter(tipo=VersionArticulo.Tipo.CORREGIDA).order_by('-creado', '-pk').first()


def version_final_vigente(articulo):
    return articulo.versiones.filter(tipo=VersionArticulo.Tipo.FINAL).order_by('-creado', '-pk').first()


# HU-64: evaluaciones, avales y decisiones sobre la version final, de la mas antigua a la mas reciente.
# Solo administrador y comite ven quien decidio; el autor nunca ve los nombres.
def historial_evaluaciones(request, articulo):
    revisiones = Revision.objects.filter(asignacion__articulo=articulo).select_related('asignacion__revisor')
    avales = AvalCorreccion.objects.filter(asignacion__articulo=articulo).select_related('asignacion__revisor', 'version')
    decisiones = DecisionVersionFinal.objects.filter(version__articulo=articulo).select_related('revisor')

    # Un revisor asignado ve lo de los demas solo despues de registrar lo suyo, en cada etapa
    propia = None
    if obtener_rol_activo(request) == 'comite':
        propia = articulo.asignaciones_revision.filter(revisor=request.user).first()
    if propia:
        if not revisiones.filter(asignacion=propia).exists():
            revisiones = revisiones.none()
        avales = avales.filter(version__in=AvalCorreccion.objects.filter(asignacion=propia).values('version'))

    con_nombres = es_gestor(request)
    nombre = lambda usuario: f'{usuario.nombres} {usuario.apellidos}'.strip() if con_nombres else None
    registros = [
        *({'tipo': 'evaluacion', 'tipo_nombre': 'Evaluación del artículo', 'decision': r.decision,
           'decision_nombre': r.get_decision_display(), 'comentario': r.comentarios, 'creado': r.creado,
           'revisor': nombre(r.asignacion.revisor)} for r in revisiones),
        *({'tipo': 'aval_correccion', 'tipo_nombre': 'Aval de la versión corregida', 'decision': a.decision,
           'decision_nombre': a.get_decision_display(), 'comentario': a.comentarios, 'creado': a.creado,
           'revisor': nombre(a.asignacion.revisor)} for a in avales),
        *({'tipo': 'decision_final', 'tipo_nombre': 'Decisión sobre la versión final', 'decision': d.decision,
           'decision_nombre': d.get_decision_display(), 'comentario': d.comentario, 'creado': d.creado,
           'revisor': nombre(d.revisor)} for d in decisiones),
    ]
    return sorted(registros, key=lambda registro: registro['creado'])


# HU-63: un miembro del comite aprueba o rechaza la ultima version final entregada.
@transaction.atomic
def decidir_version_final(request, articulo, datos):
    articulo = Articulo.objects.select_for_update().get(pk=articulo.pk, activo=True)
    if obtener_rol_activo(request) != 'comite':
        raise PermissionDenied('Debes usar el rol de comité para decidir.')
    if articulo.autor_responsable_id == request.user.pk or articulo.autores.filter(correo__iexact=request.user.correo).exists():
        raise PermissionDenied('No puedes decidir sobre un artículo del que eres autor.')
    final = version_final_vigente(articulo)
    if articulo.estado != Articulo.Estado.CORRECCION_AVALADA or final is None or not final.cesion_copyright:
        raise ValidationError('El artículo debe tener la versión final y la cesión de derechos entregadas.')
    if DecisionVersionFinal.objects.filter(version=final).exists():
        raise ValidationError('Esta versión final ya tiene una decisión.')
    decision = DecisionVersionFinal.objects.create(version=final, revisor=request.user, **datos)
    if decision.decision == DecisionVersionFinal.Decision.APROBAR:
        articulo.estado = Articulo.Estado.APROBADO_PUBLICACION
        articulo.save(update_fields=['estado', 'actualizado'])
        transaction.on_commit(lambda: enviar_correo_decision(articulo))
    else:
        transaction.on_commit(lambda: enviar_correo_decision(articulo, VERSION_FINAL_RECHAZADA))
    return decision


def entregar_version_corregida(articulo, autor, archivo):
    version = VersionArticulo(articulo=articulo, tipo=VersionArticulo.Tipo.CORREGIDA)
    try:
        with transaction.atomic():
            # El aval y la entrega bloquean el mismo articulo antes de decidir sobre su estado.
            articulo = Articulo.objects.select_for_update().filter(
                pk=articulo.pk, activo=True, autor_responsable=autor,
            ).first()
            if articulo is None:
                raise NotFound('Articulo no disponible.')
            if articulo.estado not in (Articulo.Estado.ACEPTADO, Articulo.Estado.CORRECCION_AVALADA,
                                        Articulo.Estado.CORRECCION_NO_AVALADA):
                raise ValidationError('El articulo debe haber sido aceptado en la revision.')
            if articulo.versiones.filter(tipo=VersionArticulo.Tipo.FINAL).exists():
                raise ValidationError('El articulo ya tiene una version final.')
            limite = FechaLimite.objects.filter(
                evento=articulo.evento_id, evento__activo=True, etapa=FechaLimite.Etapa.VERSION_CORREGIDA,
            ).first()
            if limite is None or timezone.now() >= limite.fecha:
                raise ValidationError('La entrega de correcciones no esta abierta.')
            if articulo.estado != Articulo.Estado.ACEPTADO:
                articulo.estado = Articulo.Estado.ACEPTADO
                articulo.save(update_fields=['estado', 'actualizado'])
            version.archivo.save(archivo.name, archivo, save=False)
            version.save()
    except Exception:
        # Storage es externo a la transaccion. Si falla el registro, retirar solo el PDF nuevo.
        if version.archivo.name:
            version.archivo.storage.delete(version.archivo.name)
        raise
    return version


def entregar_version_final(articulo, autor, archivo, cesion_copyright):
    guardados = []
    try:
        with transaction.atomic():
            # Compartir el bloqueo con las reentregas y los avales de la correccion.
            articulo = Articulo.objects.select_for_update().filter(
                pk=articulo.pk, autor_responsable=autor, activo=True,
            ).first()
            if articulo is None:
                raise NotFound('Articulo no disponible.')
            correccion = correccion_vigente(articulo)
            if (articulo.estado != Articulo.Estado.CORRECCION_AVALADA or not correccion
                    or correccion.avales.filter(decision=AvalCorreccion.Decision.AVALA).count() < 2):
                raise ValidationError('La correccion vigente debe tener el aval de los revisores.')
            limite = FechaLimite.objects.filter(
                evento_id=articulo.evento_id, evento__activo=True, etapa=FechaLimite.Etapa.VERSION_FINAL,
            ).first()
            if limite is None or timezone.now() >= limite.fecha:
                raise ValidationError('La entrega de la version final no esta abierta.')
            # HU-63: solo se puede volver a entregar si el comite rechazo la ultima version final.
            final = version_final_vigente(articulo)
            if final and not DecisionVersionFinal.objects.filter(
                version=final, decision=DecisionVersionFinal.Decision.RECHAZAR,
            ).exists():
                raise ValidationError('Ya se registro una entrega final para este articulo.')

            version = VersionArticulo(articulo=articulo, tipo=VersionArticulo.Tipo.FINAL)
            for campo, pdf in ((version.archivo, archivo), (version.cesion_copyright, cesion_copyright)):
                campo.save(pdf.name, pdf, save=False)
                guardados.append(campo)
            version.save()
    except Exception:
        # Storage no participa en la transaccion SQL. Limpiar solo los objetos de este intento.
        for campo in guardados:
            try:
                campo.storage.delete(campo.name)
            except Exception:
                logger.exception('No se pudo retirar el archivo de la entrega final: %s', campo.name)
        raise
    return version


@transaction.atomic
def registrar_aval_correccion(request, articulo, datos):
    # Todos los votos de un articulo se serializan hasta guardar su resultado.
    articulo = Articulo.objects.select_for_update().select_related('evento').get(pk=articulo.pk, activo=True)
    asignacion = validar_revisor(request, articulo)
    if not request.user.activo or not articulo.evento.activo:
        raise PermissionDenied('El revisor y la conferencia deben estar activos.')
    if articulo.asignaciones_revision.exclude(estado=AsignacionRevision.Estado.RECHAZADA).count() != 3:
        raise ValidationError('El articulo debe tener exactamente tres revisores asignados.')
    if articulo.estado not in (
        Articulo.Estado.ACEPTADO, Articulo.Estado.CORRECCION_AVALADA,
        Articulo.Estado.CORRECCION_NO_AVALADA,
    ):
        raise ValidationError('El articulo no esta en la etapa de aval de correccion.')
    version = correccion_vigente(articulo)
    if version is None or not version.archivo:
        raise ValidationError('El articulo no tiene una version corregida entregada.')
    if datos['version_id'] != version.pk:
        raise ValidationError({'version': 'Debes evaluar la version corregida vigente de este articulo.'})
    if AvalCorreccion.objects.filter(asignacion=asignacion, version=version).exists():
        raise ValidationError('Ya registraste el aval de esta version corregida.')
    aval = AvalCorreccion.objects.create(asignacion=asignacion, **datos)
    decisiones = list(version.avales.values_list('decision', flat=True))
    if decisiones.count(AvalCorreccion.Decision.AVALA) >= 2:
        estado = Articulo.Estado.CORRECCION_AVALADA
    elif decisiones.count(AvalCorreccion.Decision.NO_AVALA) >= 2:
        estado = Articulo.Estado.CORRECCION_NO_AVALADA
    else:
        estado = Articulo.Estado.ACEPTADO
    if articulo.estado != estado:
        articulo.estado = estado
        articulo.save(update_fields=['estado', 'actualizado'])
        # Con dos avales iguales se avisa a los autores; el tercer voto no cambia el estado ni repite el correo
        transaction.on_commit(lambda: enviar_correo_decision(articulo))
    return aval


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
# Tambien cubre el aval de la version corregida (HU-62) y la decision sobre la version final (HU-63).
VERSION_FINAL_RECHAZADA = 'version_final_rechazada'  # Al rechazar el estado no cambia, por eso tiene su propia clave
DECISIONES = {
    Articulo.Estado.CORRECCION_AVALADA: (
        'recibió el aval de los revisores en su versión corregida',
        'Entrega la versión final y la cesión de derechos firmada en el sistema.',
        FechaLimite.Etapa.VERSION_FINAL,
    ),
    Articulo.Estado.CORRECCION_NO_AVALADA: (
        'no recibió el aval de los revisores en su versión corregida',
        'Revisa los comentarios y entrega una nueva versión corregida.',
        FechaLimite.Etapa.VERSION_CORREGIDA,
    ),
    Articulo.Estado.APROBADO_PUBLICACION: (
        'fue aprobado para publicación',
        'No tienes que entregar nada más. El artículo podrá incluirse en la agenda de la conferencia.',
        None,
    ),
    VERSION_FINAL_RECHAZADA: (
        'tuvo su versión final rechazada por el comité',
        'Revisa el comentario del comité y entrega de nuevo la versión final y la cesión de derechos.',
        FechaLimite.Etapa.VERSION_FINAL,
    ),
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
def enviar_correo_decision(articulo, clave=None):
    decision, siguiente_paso, etapa = DECISIONES[clave or articulo.estado]
    correos = {articulo.autor_responsable.correo, *articulo.autores.values_list('correo', flat=True)}

    mensaje = (
        f'Hola, el artículo "{articulo.titulo}" de la conferencia {articulo.evento.nombre} {decision}.\n\n'
        f'Siguiente paso: {siguiente_paso}\n'
    )
    fecha = articulo.evento.fechas_limite.filter(etapa=etapa).first() if etapa else None
    if fecha:
        mensaje += f'Fecha límite: {timezone.localtime(fecha.fecha):%d/%m/%Y %I:%M %p}\n'
    mensaje += f'\nPuedes ver los detalles en: {settings.FRONTEND_URL}/articulos/{articulo.pk}\n'

    try:
        send_mail(f'Decisión sobre tu artículo "{articulo.titulo}"', mensaje, None, sorted(correos))
    except (SMTPException, OSError):
        logger.exception('No se pudo enviar el correo de decisión del artículo %s', articulo.pk)



# HU-28: resumen para el dashboard del autor. Solo usa los articulos del usuario que inicio sesion.
def resumen_autor(usuario):
    articulos = (
        Articulo.objects.filter(autor_responsable=usuario, activo=True)
        .select_related('evento')
        .prefetch_related('evento__fechas_limite', 'versiones__decision_final')
    )
    ahora = timezone.now()

    totales = {estado: 0 for estado in Articulo.Estado.values}  # Todos los estados, aunque esten en cero
    pendientes = []
    for articulo in articulos:
        totales[articulo.estado] += 1

        versiones = sorted(articulo.versiones.all(), key=lambda v: (v.creado, v.pk))
        tipos = {version.tipo for version in versiones}
        finales = [v for v in versiones if v.tipo == VersionArticulo.Tipo.FINAL]
        # La version final se entrega si no hay ninguna o si el comite rechazo la ultima (HU-63)
        decision = getattr(finales[-1], 'decision_final', None) if finales else None
        falta_final = not finales or (decision and decision.decision == DecisionVersionFinal.Decision.RECHAZAR)
        if articulo.estado == Articulo.Estado.POSTULADO and VersionArticulo.Tipo.INICIAL not in tipos:
            accion, etapa = 'Subir el PDF inicial', FechaLimite.Etapa.POSTULACION
        elif articulo.estado == Articulo.Estado.ACEPTADO and VersionArticulo.Tipo.CORREGIDA not in tipos:
            accion, etapa = 'Entregar la versión corregida', FechaLimite.Etapa.VERSION_CORREGIDA
        elif articulo.estado == Articulo.Estado.CORRECCION_NO_AVALADA:
            accion, etapa = 'Entregar una nueva versión corregida', FechaLimite.Etapa.VERSION_CORREGIDA
        elif articulo.estado == Articulo.Estado.CORRECCION_AVALADA and falta_final:
            accion, etapa = 'Entregar la versión final', FechaLimite.Etapa.VERSION_FINAL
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
        AsignacionRevision.objects.filter(articulo__in=articulos).exclude(estado=AsignacionRevision.Estado.RECHAZADA)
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
