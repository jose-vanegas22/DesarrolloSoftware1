from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from apps.eventos.models import Evento
from apps.salas.models import Sala
from apps.usuarios.models import Usuario
from .models import Sesion


class SesionesTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(
            nombre='Conferencia', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34),
        )
        cls.dia = cls.evento.fecha_inicio
        cls.sala = Sala.objects.create(nombre='Sala 1', capacidad=40)
        cls.sala_2 = Sala.objects.create(nombre='Sala 2', capacidad=40)
        cls.sala_inactiva = Sala.objects.create(nombre='Sala cerrada', capacidad=40, activo=False)
        cls.comite = Usuario.objects.create_user(
            'comite@correo.com', 'clave12345', nombres='Carlos', apellidos='Comite', es_comite=True,
        )
        cls.autor = Usuario.objects.create_user(
            'autor@correo.com', 'clave12345', nombres='Ana', apellidos='Autora', es_autor=True,
        )

    def iniciar_sesion(self, usuario, rol):
        refresh = RefreshToken.for_user(usuario)
        refresh['rol_activo'] = rol
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def datos(self, **cambios):
        datos = {
            'evento': self.evento.id, 'sala': self.sala.id, 'linea_tematica': 'sistemas_software',
            'fecha': str(self.dia), 'hora_inicio': '09:00', 'hora_fin': '10:30',
        }
        datos.update(cambios)
        return datos

    def crear(self, **cambios):
        return self.client.post('/api/sesiones/', self.datos(**cambios), format='json')

    def sesion_existente(self, sala, inicio='09:00', fin='10:30', fecha=None, evento=None):
        return Sesion.objects.create(
            evento=evento or self.evento, sala=sala, linea_tematica='sistemas_software',
            fecha=fecha or self.dia, hora_inicio=inicio, hora_fin=fin,
        )

    # ---- Crear sesiones ----

    def test_comite_crea_una_sesion(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear()

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Sesion.objects.count(), 1)

    def test_no_permite_fecha_fuera_de_la_conferencia(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(fecha=str(self.evento.fecha_fin + timedelta(days=1)))

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('fecha', respuesta.data)

    def test_no_permite_hora_de_fin_antes_del_inicio(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_fin='08:00')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('hora_fin', respuesta.data)

    def test_no_permite_duracion_que_no_sea_multiplo_de_45(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_fin='10:00')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('hora_fin', respuesta.data)

    def test_no_permite_sala_inactiva(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(sala=self.sala_inactiva.id)

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('sala', respuesta.data)

    def test_no_permite_cruce_en_la_misma_sala(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_inicio='10:00', hora_fin='10:45')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('sala', respuesta.data)

    def test_permite_sesiones_en_paralelo_en_salas_distintas(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(sala=self.sala_2.id)

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_permite_una_sesion_que_empieza_cuando_termina_otra(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_inicio='10:30', hora_fin='11:15')

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_autor_no_puede_crear_sesiones(self):
        self.iniciar_sesion(self.autor, 'autor')

        respuesta = self.crear()

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)

    def test_lista_solo_las_sesiones_de_la_conferencia(self):
        otra = Evento.objects.create(nombre='Otra', fecha_inicio=self.dia, fecha_fin=self.dia)
        self.sesion_existente(self.sala)
        self.sesion_existente(self.sala_2, evento=otra)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.get(f'/api/sesiones/?evento={self.evento.id}')

        self.assertEqual(len(respuesta.data), 1)

    # ---- Desactivar salas (criterio que viene de HU-65) ----

    def test_no_desactiva_una_sala_con_sesiones_programadas(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post(f'/api/salas/{self.sala.id}/desactivar/')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.sala.refresh_from_db()
        self.assertTrue(self.sala.activo)

    def test_desactiva_una_sala_con_sesiones_pasadas(self):
        hoy = timezone.localdate()
        pasado = Evento.objects.create(
            nombre='Pasada', fecha_inicio=hoy - timedelta(days=10), fecha_fin=hoy - timedelta(days=8),
        )
        self.sesion_existente(self.sala, fecha=hoy - timedelta(days=9), evento=pasado)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post(f'/api/salas/{self.sala.id}/desactivar/')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.sala.refresh_from_db()
        self.assertFalse(self.sala.activo)