from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento, FechaLimite
from apps.usuarios.models import Usuario
from .models import Articulo, DecisionVersionFinal, VersionArticulo


# HU-28 (SCRUM-39): dashboard del autor
class ResumenAutorTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        ahora = timezone.now()
        hoy = timezone.localdate()
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.otro_autor = Usuario.objects.create_user('otro@correo.com', es_autor=True)
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)

        cls.evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.postulacion = FechaLimite.objects.create(evento=cls.evento, etapa='postulacion', fecha=ahora + timedelta(days=5))
        cls.corregida = FechaLimite.objects.create(evento=cls.evento, etapa='version_corregida', fecha=ahora + timedelta(days=20))
        FechaLimite.objects.create(evento=cls.evento, etapa='revision', fecha=ahora - timedelta(days=1))  # Ya paso

        otro_evento = Evento.objects.create(nombre='Conferencia ajena', fecha_inicio=hoy, fecha_fin=hoy)
        FechaLimite.objects.create(evento=otro_evento, etapa='postulacion', fecha=ahora + timedelta(days=2))

        cls.sin_pdf = cls.crear(cls.autor, 'postulado', 'Sin PDF')
        con_pdf = cls.crear(cls.autor, 'postulado', 'Con PDF')
        VersionArticulo.objects.create(articulo=con_pdf, tipo='inicial', archivo='inicial.pdf')
        cls.aceptado = cls.crear(cls.autor, 'aceptado', 'Aceptado')
        cls.crear(cls.autor, 'rechazado', 'Rechazado')
        deshabilitado = cls.crear(cls.autor, 'aceptado', 'Deshabilitado')
        Articulo.objects.filter(pk=deshabilitado.pk).update(activo=False)
        cls.crear(cls.otro_autor, 'postulado', 'Ajeno', otro_evento)

    @classmethod
    def crear(cls, autor, estado, titulo, evento=None):
        return Articulo.objects.create(
            evento=evento or cls.evento, autor_responsable=autor, titulo=titulo, resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado=estado,
        )

    def consultar(self, usuario, rol='autor'):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})
        return self.client.get('/api/articulos/resumen/')

    def test_cuenta_los_articulos_del_autor_por_estado(self):
        respuesta = self.consultar(self.autor)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            respuesta.data['totales'],
            {
                'postulado': 2, 'en_revision': 0, 'aceptado': 1, 'rechazado': 1,
                'correccion_avalada': 0, 'correccion_no_avalada': 0, 'aprobado_publicacion': 0,
            },
        )

    def test_lista_las_acciones_pendientes_con_su_fecha(self):
        pendientes = self.consultar(self.autor).data['pendientes']

        self.assertEqual(
            [(p['titulo'], p['accion'], p['fecha_limite']) for p in pendientes],
            [
                ('Sin PDF', 'Subir el PDF inicial', self.postulacion.fecha),
                ('Aceptado', 'Entregar la versión corregida', self.corregida.fecha),
            ],
        )

    def test_pide_la_version_final_si_falta_o_si_la_rechazaron(self):
        final = FechaLimite.objects.create(evento=self.evento, etapa='version_final', fecha=timezone.now() + timedelta(days=30))
        self.crear(self.autor, 'correccion_avalada', 'Sin final')
        rechazada = self.crear(self.autor, 'correccion_avalada', 'Final rechazada')
        version = VersionArticulo.objects.create(articulo=rechazada, tipo='final', archivo='f.pdf', cesion_copyright='c.pdf')
        DecisionVersionFinal.objects.create(version=version, revisor=self.comite, decision='rechazar', comentario='No')
        en_espera = self.crear(self.autor, 'correccion_avalada', 'Final entregada')
        VersionArticulo.objects.create(articulo=en_espera, tipo='final', archivo='f.pdf', cesion_copyright='c.pdf')
        self.crear(self.autor, 'correccion_no_avalada', 'No avalada')

        pendientes = self.consultar(self.autor).data['pendientes']

        self.assertIn(('No avalada', 'Entregar una nueva versión corregida', self.corregida.fecha),
                      [(p['titulo'], p['accion'], p['fecha_limite']) for p in pendientes])
        finales = [p['titulo'] for p in pendientes if p['accion'] == 'Entregar la versión final']
        self.assertEqual(sorted(finales), ['Final rechazada', 'Sin final'])
        self.assertTrue(all(p['fecha_limite'] == final.fecha for p in pendientes if p['titulo'] in finales))

    def test_no_lista_acciones_con_el_plazo_vencido(self):
        FechaLimite.objects.filter(pk=self.postulacion.pk).update(fecha=timezone.now() - timedelta(days=1))

        pendientes = self.consultar(self.autor).data['pendientes']

        self.assertEqual([p['titulo'] for p in pendientes], ['Aceptado'])

    def test_muestra_las_proximas_fechas_solo_de_sus_conferencias(self):
        fechas = self.consultar(self.autor).data['proximas_fechas']

        self.assertEqual([f['etapa'] for f in fechas], ['Postulación', 'Versión corregida'])
        self.assertTrue(all(f['conferencia'] == 'Conferencia' for f in fechas))

    def test_otro_autor_solo_ve_sus_articulos(self):
        respuesta = self.consultar(self.otro_autor)

        self.assertEqual(respuesta.data['totales']['postulado'], 1)
        self.assertEqual(respuesta.data['totales']['aceptado'], 0)

    def test_comite_no_puede_consultar_el_resumen_del_autor(self):
        respuesta = self.consultar(self.comite, 'comite')

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)
