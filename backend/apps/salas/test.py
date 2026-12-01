from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from apps.usuarios.models import Usuario
from .models import Sala


class SalasTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.comite = Usuario.objects.create_user(
            'comite@correo.com', 'clave12345', nombres='Carlos', apellidos='Comite', es_comite=True,
        )
        cls.autor = Usuario.objects.create_user(
            'autor@correo.com', 'clave12345', nombres='Ana', apellidos='Autora', es_autor=True,
        )
        cls.sala = Sala.objects.create(nombre='Sala 1', capacidad=40)

    def iniciar_sesion(self, usuario, rol):
        refresh = RefreshToken.for_user(usuario)
        refresh['rol_activo'] = rol
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_comite_registra_una_sala(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post('/api/salas/', {'nombre': 'Sala 2', 'capacidad': 30}, format='json')

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Sala.objects.filter(nombre='Sala 2', activo=True).exists())

    def test_no_permite_dos_salas_con_el_mismo_nombre(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post('/api/salas/', {'nombre': 'Sala 1', 'capacidad': 20}, format='json')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Sala.objects.filter(nombre='Sala 1').count(), 1)

    def test_no_permite_capacidad_cero(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post('/api/salas/', {'nombre': 'Sala 3', 'capacidad': 0}, format='json')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_comite_desactiva_y_activa_una_sala(self):
        self.iniciar_sesion(self.comite, 'comite')

        self.client.post(f'/api/salas/{self.sala.id}/desactivar/')
        self.sala.refresh_from_db()
        self.assertFalse(self.sala.activo)

        self.client.post(f'/api/salas/{self.sala.id}/activar/')
        self.sala.refresh_from_db()
        self.assertTrue(self.sala.activo)

    def test_filtra_las_salas_activas(self):
        Sala.objects.create(nombre='Sala inactiva', capacidad=10, activo=False)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.get('/api/salas/?activo=true')

        self.assertEqual([sala['nombre'] for sala in respuesta.data], ['Sala 1'])

    def test_autor_puede_consultar_las_salas(self):
        self.iniciar_sesion(self.autor, 'autor')

        respuesta = self.client.get('/api/salas/')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

    def test_autor_no_puede_registrar_ni_desactivar_salas(self):
        self.iniciar_sesion(self.autor, 'autor')

        registrar = self.client.post('/api/salas/', {'nombre': 'Sala 4', 'capacidad': 10}, format='json')
        desactivar = self.client.post(f'/api/salas/{self.sala.id}/desactivar/')

        self.assertEqual(registrar.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(desactivar.status_code, status.HTTP_403_FORBIDDEN)

    def test_sin_sesion_no_puede_consultar_salas(self):
        respuesta = self.client.get('/api/salas/')

        self.assertEqual(respuesta.status_code, status.HTTP_401_UNAUTHORIZED)