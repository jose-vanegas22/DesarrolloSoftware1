from django.db import models
from apps.articulos.models import Articulo
from apps.eventos.models import Evento
from apps.salas.models import Sala


DURACION_PONENCIA = 45  # Minutos que dura cada ponencia, incluidas las preguntas


class Sesion(models.Model):
    evento = models.ForeignKey(Evento, on_delete=models.PROTECT, related_name='sesiones')
    sala = models.ForeignKey(Sala, on_delete=models.PROTECT, related_name='sesiones')  # PROTECT: una sala con sesiones no se puede borrar
    linea_tematica = models.CharField(max_length=30, choices=Articulo.LineaTematica.choices)
    fecha = models.DateField()
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['fecha', 'hora_inicio', 'sala__nombre']

    def __str__(self):
        return f'{self.evento} - {self.sala} {self.fecha} {self.hora_inicio}'



class Ponencia(models.Model):
    sesion = models.ForeignKey(Sesion, on_delete=models.PROTECT, related_name='ponencias')
    articulo = models.OneToOneField(Articulo, on_delete=models.PROTECT, related_name='ponencia')  # Un articulo solo aparece una vez en la agenda
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()

    class Meta:
        ordering = ['hora_inicio']

    def __str__(self):
        return f'{self.articulo} - {self.sesion} {self.hora_inicio}'