from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento
from apps.salas.models import Sala
from apps.usuarios.models import Usuario
from apps.articulos.models import Articulo
from .models import Ponencia, Sesion


# HU-49 (SCRUM-86): propuesta automatica de agenda
class PropuestaAgendaTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(
            nombre='Conferencia', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34),
        )
        cls.dia = cls.evento.fecha_inicio
        cls.sala_1 = Sala.objects.create(nombre='Sala 1', capacidad=40)
        cls.sala_2 = Sala.objects.create(nombre='Sala 2', capacidad=40)
        # Dos espacios de 45 minutos: 9:00 y 9:45
        cls.sesion = Sesion.objects.create(
            evento=cls.evento, sala=cls.sala_1, linea_tematica='sistemas_software',
            fecha=cls.dia, hora_inicio='09:00', hora_fin='10:30',
        )
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.autores = [Usuario.objects.create_user(f'autor{i}@correo.com', es_autor=True) for i in range(3)]

        cls.primero = cls.crear(cls.autores[0])
        cls.segundo = cls.crear(cls.autores[1])
        cls.sin_cupo = cls.crear(cls.autores[2])
        cls.sin_sesion = cls.crear(cls.autores[0], linea='sistemas_inteligentes')
        cls.solo_aceptado = cls.crear(cls.autores[1], estado='aceptado')  # Aun no tiene la version final aprobada

    @classmethod
    def crear(cls, autor, estado='aprobado_publicacion', linea='sistemas_software', evento=None):
        return Articulo.objects.create(
            evento=evento or cls.evento, autor_responsable=autor, titulo=f'Articulo {autor.correo}', resumen='Resumen',
            palabras_clave='prueba', linea_tematica=linea, estado=estado,
        )

    def setUp(self):
        self.client.force_authenticate(user=self.comite, token={'rol_activo': 'comite'})

    def generar(self):
        return self.client.post(f'/api/agenda/{self.evento.id}/propuesta/')

    def guardar(self, asignaciones):
        return self.client.post(f'/api/agenda/{self.evento.id}/propuesta/guardar/', {'asignaciones': asignaciones}, format='json')

    def test_propone_sin_guardar_e_informa_los_no_asignados(self):
        respuesta = self.generar()

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [(a['articulo'], str(a['hora_inicio']), str(a['hora_fin'])) for a in respuesta.data['asignaciones']],
            [(self.primero.id, '09:00:00', '09:45:00'), (self.segundo.id, '09:45:00', '10:30:00')],
        )
        motivos = {n['articulo']: n['motivo'] for n in respuesta.data['no_asignados']}
        self.assertEqual(set(motivos), {self.sin_cupo.id, self.sin_sesion.id})  # El solo aceptado no entra
        self.assertIn('cupo', motivos[self.sin_cupo.id])
        self.assertIn('No hay sesiones', motivos[self.sin_sesion.id])
        self.assertFalse(Ponencia.objects.exists())

    def test_no_cruza_a_un_autor_entre_salas(self):
        Sesion.objects.create(
            evento=self.evento, sala=self.sala_2, linea_tematica='sistemas_software',
            fecha=self.dia, hora_inicio='09:00', hora_fin='10:30',
        )
        otro_del_mismo_autor = self.crear(self.autores[0])

        asignaciones = self.generar().data['asignaciones']

        del_autor = [a for a in asignaciones if a['articulo'] in (self.primero.id, otro_del_mismo_autor.id)]
        self.assertEqual(len(del_autor), 2)
        self.assertNotEqual(del_autor[0]['hora_inicio'], del_autor[1]['hora_inicio'])

    def test_al_aceptar_guarda_las_ponencias(self):
        asignaciones = [{'articulo': a['articulo'], 'sesion': a['sesion']} for a in self.generar().data['asignaciones']]

        respuesta = self.guardar(asignaciones)

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED, respuesta.data)
        self.assertEqual(respuesta.data['guardadas'], 2)
        self.assertEqual(set(Ponencia.objects.values_list('articulo', flat=True)), {self.primero.id, self.segundo.id})

    def test_si_una_asignacion_no_es_valida_no_guarda_ninguna(self):
        ajeno = self.crear(self.autores[2], evento=Evento.objects.create(
            nombre='Otra', fecha_inicio=self.dia, fecha_fin=self.dia,
        ))

        respuesta = self.guardar([
            {'articulo': self.primero.id, 'sesion': self.sesion.id},
            {'articulo': ajeno.id, 'sesion': self.sesion.id},
        ])

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Ponencia.objects.exists())

    def test_solo_administrador_y_comite_la_generan(self):
        self.client.force_authenticate(user=self.autores[0], token={'rol_activo': 'autor'})

        self.assertEqual(self.generar().status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.guardar([]).status_code, status.HTTP_403_FORBIDDEN)
