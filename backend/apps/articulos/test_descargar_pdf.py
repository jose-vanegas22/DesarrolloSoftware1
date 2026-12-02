from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento
from apps.usuarios.models import Usuario
from .models import Articulo, VersionArticulo


# HU-78 (SCRUM-542): descargar el PDF de un articulo
class DescargarPdfTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.otro_autor = Usuario.objects.create_user('otro@correo.com', es_autor=True)
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.administrador = Usuario.objects.create_user('admin@correo.com', es_administrador=True)

        cls.articulo = cls.crear_articulo(evento, cls.autor)
        cls.inicial = VersionArticulo.objects.create(articulo=cls.articulo, tipo='inicial', archivo='inicial.pdf')
        VersionArticulo.objects.create(articulo=cls.articulo, tipo='corregida', archivo='corregida.pdf')
        cls.sin_pdf = cls.crear_articulo(evento, cls.autor)

    @staticmethod
    def crear_articulo(evento, autor):
        return Articulo.objects.create(
            evento=evento, autor_responsable=autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software',
        )

    def autenticar(self, usuario, rol):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})

    def descargar(self, articulo, version=''):
        return self.client.get(f'/api/articulos/{articulo.pk}/descargar/', {'version': version} if version else {})

    def test_autor_descarga_la_version_vigente(self):
        self.autenticar(self.autor, 'autor')

        respuesta = self.descargar(self.articulo)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertTrue(respuesta.data['url'].endswith('corregida.pdf'))
        self.assertEqual(respuesta.data['tipo'], 'corregida')

    def test_descarga_una_version_anterior(self):
        self.autenticar(self.autor, 'autor')

        respuesta = self.descargar(self.articulo, self.inicial.pk)

        self.assertTrue(respuesta.data['url'].endswith('inicial.pdf'))

    def test_autor_no_descarga_articulos_ajenos(self):
        self.autenticar(self.otro_autor, 'autor')

        respuesta = self.descargar(self.articulo)

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_comite_y_administrador_descargan_cualquier_articulo(self):
        for usuario, rol in [(self.comite, 'comite'), (self.administrador, 'administrador')]:
            with self.subTest(rol=rol):
                self.autenticar(usuario, rol)
                self.assertEqual(self.descargar(self.articulo).status_code, status.HTTP_200_OK)

    def test_articulo_deshabilitado_no_se_descarga(self):
        Articulo.objects.filter(pk=self.articulo.pk).update(activo=False)
        self.autenticar(self.comite, 'comite')

        respuesta = self.descargar(self.articulo)

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_articulo_sin_pdf_responde_con_mensaje(self):
        self.autenticar(self.autor, 'autor')

        respuesta = self.descargar(self.sin_pdf)

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(str(respuesta.data['detail']), 'El artículo todavía no tiene PDF.')

    def test_no_descarga_la_version_de_otro_articulo(self):
        otra = VersionArticulo.objects.create(articulo=self.sin_pdf, tipo='inicial', archivo='otra.pdf')
        self.autenticar(self.autor, 'autor')

        respuesta = self.descargar(self.articulo, otra.pk)

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)

    def test_sin_sesion_responde_401(self):
        respuesta = self.descargar(self.articulo)

        self.assertEqual(respuesta.status_code, status.HTTP_401_UNAUTHORIZED)