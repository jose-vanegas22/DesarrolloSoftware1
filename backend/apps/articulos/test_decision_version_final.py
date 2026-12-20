from datetime import timedelta
from io import BytesIO
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from pypdf import PdfWriter
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento, FechaLimite
from apps.usuarios.models import Usuario
from .models import Articulo, AsignacionRevision, AvalCorreccion, Autor, DecisionVersionFinal


# HU-63 (SCRUM-206): aprobar o rechazar la version final
class DecisionVersionFinalTests(APITestCase):

    def setUp(self):
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        FechaLimite.objects.create(evento=evento, etapa=FechaLimite.Etapa.VERSION_FINAL,
                                   fecha=timezone.now() + timedelta(days=1))
        self.autor = Usuario.objects.create_user('autor@decision.test', es_autor=True)
        self.comite = Usuario.objects.create_user('comite@decision.test', es_comite=True)
        self.articulo = Articulo.objects.create(
            evento=evento, autor_responsable=self.autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='correccion_avalada',
        )
        corregida = self.articulo.versiones.create(tipo='corregida', archivo='corregida.pdf')
        for i in range(2):
            revisor = Usuario.objects.create_user(f'r{i}@decision.test', es_comite=True)
            asignacion = AsignacionRevision.objects.create(articulo=self.articulo, revisor=revisor)
            AvalCorreccion.objects.create(asignacion=asignacion, version=corregida, decision='avala', comentarios='Bien')
        self.final = self.articulo.versiones.create(tipo='final', archivo='final.pdf', cesion_copyright='cesion.pdf')
        self.url = f'/api/articulos/{self.articulo.pk}/decision-final/'

    def decidir(self, datos, usuario=None, rol='comite'):
        self.client.force_authenticate(user=usuario or self.comite, token={'rol_activo': rol})
        return self.client.post(self.url, datos)

    def test_aprobar_deja_el_articulo_aprobado_para_publicacion(self):
        respuesta = self.decidir({'decision': 'aprobar'})

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED, respuesta.data)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'aprobado_publicacion')
        decision = DecisionVersionFinal.objects.get()
        self.assertEqual((decision.version, decision.revisor), (self.final, self.comite))

    def test_rechazar_exige_comentario(self):
        respuesta = self.decidir({'decision': 'rechazar', 'comentario': '  '})

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('comentario', respuesta.data)

    def test_basta_una_decision_por_version(self):
        self.decidir({'decision': 'rechazar', 'comentario': 'Falta la bibliografia.'})
        otro = Usuario.objects.create_user('otro@decision.test', es_comite=True)

        self.assertEqual(self.decidir({'decision': 'aprobar'}, otro).status_code, status.HTTP_400_BAD_REQUEST)

    def test_tras_rechazar_el_autor_ve_el_comentario_y_puede_entregar_de_nuevo(self):
        self.decidir({'decision': 'rechazar', 'comentario': 'Falta la bibliografia.'})
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})

        detalle = self.client.get(f'/api/articulos/{self.articulo.pk}/').data
        self.assertEqual(detalle['decision_final']['comentario'], 'Falta la bibliografia.')
        self.assertFalse(detalle['tiene_version_final'])
        self.assertNotIn('revisor', detalle['decision_final'])

        pdf = BytesIO()
        escritor = PdfWriter()
        escritor.add_blank_page(width=300, height=400)
        escritor.write(pdf)
        datos = {campo: SimpleUploadedFile('documento.pdf', pdf.getvalue()) for campo in ('archivo', 'cesion_copyright')}
        respuesta = self.client.post(f'/api/articulos/{self.articulo.pk}/version-final/', datos, format='multipart')
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED, respuesta.data)
        # La nueva entrega queda sin decision, lista para que el comite la revise
        self.assertIsNone(self.client.get(f'/api/articulos/{self.articulo.pk}/').data['decision_final'])

    def test_avisa_por_correo_al_autor_la_decision(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.decidir({'decision': 'rechazar', 'comentario': 'Falta la bibliografia.'})
        self.assertIn('versión final rechazada', mail.outbox[0].body)
        self.assertIn('Fecha límite', mail.outbox[0].body)

        DecisionVersionFinal.objects.all().delete()
        with self.captureOnCommitCallbacks(execute=True):
            self.decidir({'decision': 'aprobar'})
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(mail.outbox[1].to, [self.autor.correo])
        self.assertIn('fue aprobado para publicación', mail.outbox[1].body)

    def test_sin_cesion_de_derechos_no_se_puede_decidir(self):
        self.final.cesion_copyright = ''
        self.final.save()

        self.assertEqual(self.decidir({'decision': 'aprobar'}).status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_autor_o_coautor_no_puede_decidir(self):
        Autor.objects.create(articulo=self.articulo, nombre='Coautor', afiliacion='U', correo=self.comite.correo)

        self.assertEqual(self.decidir({'decision': 'aprobar'}).status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.decidir({'decision': 'aprobar'}, self.autor, 'autor').status_code, status.HTTP_403_FORBIDDEN)
