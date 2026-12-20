from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento
from apps.usuarios.models import Usuario
from .models import Articulo, VersionArticulo


# HU-22 (SCRUM-33): historial de versiones del articulo
class HistorialVersionesTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.otro_autor = Usuario.objects.create_user('otro@correo.com', es_autor=True)
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.articulo = Articulo.objects.create(
            evento=evento, autor_responsable=cls.autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='correccion_avalada',
        )
        cls.inicial = VersionArticulo.objects.create(articulo=cls.articulo, tipo='inicial', archivo='inicial.pdf')
        VersionArticulo.objects.create(articulo=cls.articulo, tipo='corregida', archivo='corregida.pdf')
        cls.final = VersionArticulo.objects.create(
            articulo=cls.articulo, tipo='final', archivo='final.pdf', cesion_copyright='cesion.pdf',
        )

    def consultar(self, usuario, rol='autor'):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})
        return self.client.get(f'/api/articulos/{self.articulo.pk}/versiones/')

    def test_lista_las_versiones_de_la_mas_reciente_a_la_mas_antigua(self):
        respuesta = self.consultar(self.autor)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual([v['tipo'] for v in respuesta.data], ['final', 'corregida', 'inicial'])
        self.assertEqual([v['vigente'] for v in respuesta.data], [True, False, False])
        self.assertEqual([v['tiene_cesion'] for v in respuesta.data], [True, False, False])

    def test_el_comite_ve_el_historial_de_cualquier_articulo(self):
        self.assertEqual(self.consultar(self.comite, 'comite').status_code, status.HTTP_200_OK)

    def test_un_autor_no_ve_el_historial_de_un_articulo_ajeno(self):
        self.assertEqual(self.consultar(self.otro_autor).status_code, status.HTTP_404_NOT_FOUND)

    def test_descarga_la_cesion_de_derechos_de_la_version_final(self):
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})
        url = f'/api/articulos/{self.articulo.pk}/descargar/'

        cesion = self.client.get(url, {'version': self.final.pk, 'documento': 'cesion'})
        sin_cesion = self.client.get(url, {'version': self.inicial.pk, 'documento': 'cesion'})

        self.assertTrue(cesion.data['url'].endswith('cesion.pdf'))
        self.assertEqual(sin_cesion.status_code, status.HTTP_404_NOT_FOUND)
