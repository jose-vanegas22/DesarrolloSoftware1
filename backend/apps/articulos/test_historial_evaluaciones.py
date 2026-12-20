from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento
from apps.usuarios.models import Usuario
from .models import Articulo, AsignacionRevision, AvalCorreccion, DecisionVersionFinal, Revision, VersionArticulo


# HU-64 (SCRUM-225): historial de evaluaciones del articulo
class HistorialEvaluacionesTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.otro_autor = Usuario.objects.create_user('otro@correo.com', es_autor=True)
        cls.admin = Usuario.objects.create_user('admin@correo.com', es_administrador=True)
        cls.revisores = [
            Usuario.objects.create_user(f'r{i}@correo.com', nombres='Revisor', apellidos=str(i), es_comite=True)
            for i in range(3)
        ]
        cls.articulo = Articulo.objects.create(
            evento=evento, autor_responsable=cls.autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='aprobado_publicacion',
        )
        inicial = VersionArticulo.objects.create(articulo=cls.articulo, tipo='inicial', archivo='inicial.pdf')
        corregida = VersionArticulo.objects.create(articulo=cls.articulo, tipo='corregida', archivo='corregida.pdf')
        final = VersionArticulo.objects.create(articulo=cls.articulo, tipo='final', archivo='final.pdf', cesion_copyright='c.pdf')
        cls.asignaciones = [AsignacionRevision.objects.create(articulo=cls.articulo, revisor=r) for r in cls.revisores]
        # El tercer revisor evalua pero no avala la correccion
        for asignacion in cls.asignaciones:
            Revision.objects.create(asignacion=asignacion, version=inicial, decision='aceptar', comentarios='Buen trabajo')
        for asignacion in cls.asignaciones[:2]:
            AvalCorreccion.objects.create(asignacion=asignacion, version=corregida, decision='avala', comentarios='Corregido')
        DecisionVersionFinal.objects.create(version=final, revisor=cls.revisores[0], decision='aprobar', comentario='Lista')

    def consultar(self, usuario, rol):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})
        return self.client.get(f'/api/articulos/{self.articulo.pk}/historial/')

    def test_ordena_por_fecha_evaluaciones_avales_y_decision_final(self):
        respuesta = self.consultar(self.admin, 'administrador')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [r['tipo'] for r in respuesta.data],
            ['evaluacion'] * 3 + ['aval_correccion'] * 2 + ['decision_final'],
        )
        fechas = [r['creado'] for r in respuesta.data]
        self.assertEqual(fechas, sorted(fechas))
        self.assertEqual(
            (respuesta.data[-1]['decision_nombre'], respuesta.data[-1]['comentario']), ('Aprobada', 'Lista'),
        )

    def test_administrador_y_comite_ven_los_nombres(self):
        self.assertEqual(self.consultar(self.admin, 'administrador').data[0]['revisor'], 'Revisor 0')
        self.assertEqual(self.consultar(self.revisores[0], 'comite').data[0]['revisor'], 'Revisor 0')

    def test_el_autor_ve_su_historial_sin_nombres(self):
        respuesta = self.consultar(self.autor, 'autor')

        self.assertEqual(len(respuesta.data), 6)
        self.assertTrue(all(r['revisor'] is None for r in respuesta.data))
        self.assertEqual(self.consultar(self.otro_autor, 'autor').status_code, status.HTTP_404_NOT_FOUND)

    def test_el_revisor_ve_los_avales_de_los_demas_solo_tras_registrar_el_suyo(self):
        tipos = [r['tipo'] for r in self.consultar(self.revisores[2], 'comite').data]

        self.assertEqual(tipos, ['evaluacion'] * 3 + ['decision_final'])

    def test_el_revisor_no_ve_evaluaciones_antes_de_registrar_la_suya(self):
        Revision.objects.filter(asignacion=self.asignaciones[2]).delete()

        tipos = [r['tipo'] for r in self.consultar(self.revisores[2], 'comite').data]

        self.assertNotIn('evaluacion', tipos)
