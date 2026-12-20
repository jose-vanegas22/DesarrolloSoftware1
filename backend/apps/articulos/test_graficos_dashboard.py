from datetime import datetime, timedelta
from unittest import mock
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento
from apps.usuarios.models import Usuario
from .models import Articulo, AsignacionRevision, Revision


# HU-73 (SCRUM-467): graficos del dashboard de administracion y comite
class GraficosDashboardTests(APITestCase):
    URL = '/api/articulos/graficos/'

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.administrador = Usuario.objects.create_user('admin@correo.com', es_administrador=True)
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.ana = Usuario.objects.create_user('ana@correo.com', nombres='Ana', apellidos='Ruiz', es_comite=True)
        cls.beto = Usuario.objects.create_user('beto@correo.com', nombres='Beto', apellidos='Gil', es_comite=True)

        cls.evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.otro_evento = Evento.objects.create(nombre='Otra conferencia', fecha_inicio=hoy, fecha_fin=hoy)

        # Tres dias de postulaciones: 2 el primero, ninguna el segundo y 1 el tercero (el deshabilitado no cuenta)
        dia1 = timezone.make_aware(datetime(2026, 12, 1, 9, 0))
        dia3 = timezone.make_aware(datetime(2026, 12, 3, 23, 30))  # Tarde en la noche: sigue siendo el 3 en Colombia
        cls.en_revision = cls.crear('en_revision', 'sistemas_software', dia1)
        cls.crear('postulado', 'sistemas_inteligentes', dia1)
        cls.crear('aceptado', 'sistemas_software', dia3)
        deshabilitado = cls.crear('rechazado', 'sistemas_software', dia3)
        Articulo.objects.filter(pk=deshabilitado.pk).update(activo=False)
        cls.crear('postulado', 'sistemas_software', dia1, cls.otro_evento)

        # Ana evaluo un articulo y tiene otro pendiente; Beto tiene uno pendiente
        AsignacionRevision.objects.create(articulo=cls.en_revision, revisor=cls.beto)
        hecha = AsignacionRevision.objects.create(articulo=cls.en_revision, revisor=cls.ana)
        Revision.objects.create(asignacion=hecha, decision='aceptar', comentarios='Bien')
        aceptado = Articulo.objects.get(estado='aceptado', evento=cls.evento)
        AsignacionRevision.objects.create(articulo=aceptado, revisor=cls.ana)
        # Una asignacion en un articulo deshabilitado no cuenta
        AsignacionRevision.objects.create(articulo=deshabilitado, revisor=cls.beto)

    @classmethod
    def crear(cls, estado, linea, creado, evento=None):
        with mock.patch('django.utils.timezone.now', return_value=creado):  # creado se llena solo con la hora actual
            return Articulo.objects.create(
                evento=evento or cls.evento, autor_responsable=cls.autor, titulo=f'{estado} {linea}',
                resumen='Resumen', palabras_clave='prueba', linea_tematica=linea, estado=estado,
            )

    def consultar(self, usuario=None, rol='comite', evento=None):
        self.client.force_authenticate(user=usuario or self.comite, token={'rol_activo': rol})
        return self.client.get(self.URL, {'evento': self.evento.pk if evento is None else evento})

    def test_cuenta_los_articulos_por_estado_sin_deshabilitados(self):
        respuesta = self.consultar()

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data['evento'], {'id': self.evento.pk, 'nombre': 'Conferencia'})
        self.assertEqual(
            {fila['estado']: fila['total'] for fila in respuesta.data['por_estado']},
            {'postulado': 1, 'en_revision': 1, 'aceptado': 1, 'rechazado': 0,
             'correccion_avalada': 0, 'correccion_no_avalada': 0, 'aprobado_publicacion': 0},
        )

    def test_incluye_todas_las_lineas_tematicas_aunque_esten_en_cero(self):
        lineas = self.consultar().data['por_linea_tematica']

        self.assertEqual(len(lineas), len(Articulo.LineaTematica.choices))
        totales = {fila['linea_tematica']: fila['total'] for fila in lineas}
        self.assertEqual(totales['sistemas_software'], 2)
        self.assertEqual(totales['sistemas_inteligentes'], 1)
        self.assertEqual(totales['educacion_informatica'], 0)
        self.assertEqual(lineas[0]['texto'], 'Sistemas Inteligentes')

    def test_postulaciones_por_dia_llena_los_dias_sin_postulaciones(self):
        dias = self.consultar().data['postulaciones_por_dia']

        self.assertEqual(
            dias,
            [
                {'fecha': '2026-12-01', 'total': 2},
                {'fecha': '2026-12-02', 'total': 0},
                {'fecha': '2026-12-03', 'total': 1},
            ],
        )

    def test_evaluaciones_completadas_y_pendientes_por_revisor(self):
        revisores = self.consultar().data['evaluaciones_por_revisor']

        self.assertEqual(
            [(r['nombre'], r['completadas'], r['pendientes']) for r in revisores],
            [('Ana Ruiz', 1, 1), ('Beto Gil', 0, 1)],
        )

    def test_cambia_los_datos_al_elegir_otra_conferencia(self):
        respuesta = self.consultar(evento=self.otro_evento.pk)

        self.assertEqual(respuesta.data['evento']['nombre'], 'Otra conferencia')
        self.assertEqual(sum(fila['total'] for fila in respuesta.data['por_estado']), 1)
        self.assertEqual(respuesta.data['evaluaciones_por_revisor'], [])

    def test_conferencia_sin_articulos_devuelve_ceros_y_listas_vacias(self):
        hoy = timezone.localdate()
        vacio = Evento.objects.create(nombre='Vacía', fecha_inicio=hoy, fecha_fin=hoy)

        datos = self.consultar(evento=vacio.pk).data

        self.assertTrue(all(fila['total'] == 0 for fila in datos['por_estado']))
        self.assertEqual(datos['postulaciones_por_dia'], [])
        self.assertEqual(datos['evaluaciones_por_revisor'], [])

    def test_el_administrador_tambien_puede_verlos(self):
        respuesta = self.consultar(self.administrador, 'administrador')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

    def test_un_autor_recibe_403(self):
        respuesta = self.consultar(self.autor, 'autor')

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)

    def test_un_comite_que_entro_como_autor_recibe_403(self):
        multirol = Usuario.objects.create_user('multi@correo.com', es_autor=True, es_comite=True)

        respuesta = self.consultar(multirol, 'autor')

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)

    def test_sin_sesion_recibe_401(self):
        respuesta = self.client.get(self.URL, {'evento': self.evento.pk})

        self.assertEqual(respuesta.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_sin_conferencia_o_con_un_valor_raro_responde_400(self):
        self.client.force_authenticate(user=self.comite, token={'rol_activo': 'comite'})

        self.assertEqual(self.client.get(self.URL).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get(self.URL, {'evento': 'abc'}).status_code, status.HTTP_400_BAD_REQUEST)

    def test_conferencia_inexistente_responde_404(self):
        respuesta = self.consultar(evento=99999)

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
