from django.conf import settings
from django.db import models
import uuid


class Articulo(models.Model):
    class LineaTematica(models.TextChoices):
        SISTEMAS_INTELIGENTES = 'sistemas_inteligentes', 'Sistemas Inteligentes'
        TECNOLOGIAS_INFORMATICA = 'tecnologias_informatica', 'Tecnologías en Informática'
        EDUCACION_INFORMATICA = 'educacion_informatica', 'Educación en Informática'
        SISTEMAS_SOFTWARE = 'sistemas_software', 'Sistemas de Software'
        SOFTWARE_PRACTICA = 'software_practica', 'Software en la práctica'

    class Estado(models.TextChoices):
        POSTULADO = 'postulado', 'Postulado'
        EN_REVISION = 'en_revision', 'En revisión'
        ACEPTADO = 'aceptado', 'Aceptado'
        RECHAZADO = 'rechazado', 'Rechazado'
        CORRECCION_AVALADA = 'correccion_avalada', 'Corrección avalada'
        CORRECCION_NO_AVALADA = 'correccion_no_avalada', 'Corrección no avalada'
        APROBADO_PUBLICACION = 'aprobado_publicacion', 'Aprobado para publicación'

    evento = models.ForeignKey('eventos.Evento', on_delete=models.PROTECT, related_name='articulos') # Evita borrar eventos que tengan articulos asociados
    autor_responsable = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='articulos') # Evita borrar usuarios que tengan articulos asociados
    titulo = models.CharField(max_length=255)
    resumen = models.TextField()
    palabras_clave = models.CharField(max_length=255)
    linea_tematica = models.CharField(max_length=30, choices=LineaTematica.choices)
    estado = models.CharField(max_length=30, choices=Estado.choices, default=Estado.POSTULADO)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-creado']

    def __str__(self):
        return self.titulo


# Autores del artículo. Pueden no tener cuenta en Conecta.
class Autor(models.Model):
    articulo = models.ForeignKey(Articulo, on_delete=models.CASCADE, related_name='autores')
    nombre = models.CharField(max_length=200)
    afiliacion = models.CharField(max_length=200)
    correo = models.EmailField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['articulo', 'correo'], name='autor_unico_por_articulo'),
        ]

    def __str__(self):
        return self.nombre


# Nos permite guardar el archivo 
def ruta_pdf(version, nombre):
    return f'{version.articulo_id}/{uuid.uuid4().hex}.pdf'


# Maximo de articulos que puede revisar un mismo miembro del comite.
MAX_ARTICULOS_POR_REVISOR = 3


# Cada PDF entregado de un articulo. Se guardan todas para conservar el historial.
class VersionArticulo(models.Model):
    class Tipo(models.TextChoices):
        INICIAL = 'inicial', 'Inicial'
        CORREGIDA = 'corregida', 'Corregida'
        FINAL = 'final', 'Final'

    articulo = models.ForeignKey(Articulo, on_delete=models.CASCADE, related_name='versiones')
    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    archivo = models.FileField(upload_to=ruta_pdf)
    cesion_copyright = models.FileField(upload_to=ruta_pdf, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['creado']

    def __str__(self):
        return f'{self.articulo} - {self.get_tipo_display()}'


class AsignacionRevision(models.Model):
    # HU-74: el revisor acepta o rechaza la asignacion antes de evaluar
    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente de respuesta'
        ACEPTADA = 'aceptada', 'Aceptada'
        RECHAZADA = 'rechazada', 'Rechazada'

    articulo = models.ForeignKey(Articulo, on_delete=models.PROTECT, related_name='asignaciones_revision')
    revisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='asignaciones_revision')
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    motivo_rechazo = models.TextField(blank=True)
    respondido = models.DateTimeField(null=True, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['articulo', 'revisor'], name='revisor_unico_por_articulo'),
        ]

    def __str__(self):
        return f'{self.articulo} - {self.revisor}'


class Revision(models.Model):
    class Decision(models.TextChoices):
        ACEPTAR = 'aceptar', 'Aceptar'
        RECHAZAR = 'rechazar', 'Rechazar'

    # OneToOne crea una restricción UNIQUE: una asignación solo puede evaluarse una vez.
    asignacion = models.OneToOneField(AsignacionRevision, on_delete=models.PROTECT, related_name='revision')
    version = models.ForeignKey(VersionArticulo, on_delete=models.PROTECT, related_name='revisiones', null=True)  # PDF que se evaluo
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comentarios = models.TextField()
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['creado']

    def __str__(self):
        return f'{self.asignacion} - {self.get_decision_display()}'


# HU-62: conserva el aval de cada entrega sin modificar la revision inicial.
class AvalCorreccion(models.Model):
    class Decision(models.TextChoices):
        AVALA = 'avala', 'Avala'
        NO_AVALA = 'no_avala', 'No avala'

    asignacion = models.ForeignKey(AsignacionRevision, on_delete=models.PROTECT, related_name='avales')
    version = models.ForeignKey(VersionArticulo, on_delete=models.PROTECT, related_name='avales')
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comentarios = models.TextField()
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['creado', 'id']
        constraints = [
            models.UniqueConstraint(fields=['asignacion', 'version'], name='aval_unico_por_asignacion_version'),
        ]


# HU-63: decision de un miembro del comite sobre una version final. Basta con una por version entregada.
class DecisionVersionFinal(models.Model):
    class Decision(models.TextChoices):
        APROBAR = 'aprobar', 'Aprobada'
        RECHAZAR = 'rechazar', 'Rechazada'

    version = models.OneToOneField(VersionArticulo, on_delete=models.PROTECT, related_name='decision_final')
    revisor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='decisiones_finales')
    decision = models.CharField(max_length=10, choices=Decision.choices)
    comentario = models.TextField(blank=True)  # Obligatorio al rechazar, lo valida el serializer
    creado = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.version} - {self.get_decision_display()}'
