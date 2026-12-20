from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento, FechaLimite
from apps.usuarios.models import Usuario
from .models import Articulo, AsignacionRevision, Revision


# HU-66 (SCRUM-269): revisiones asignadas al revisor que consulta
class MisRevisionesTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.limite = FechaLimite.objects.create(evento=evento, etapa='revision', fecha=timezone.now() + timedelta(days=5))
        autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.revisor = Usuario.objects.create_user('revisor@correo.com', es_comite=True)
        cls.otro = Usuario.objects.create_user('otro@correo.com', es_comite=True)

        def asignar(titulo, estado, revisor=None, activo=True):
            articulo = Articulo.objects.create(
                evento=evento, autor_responsable=autor, titulo=titulo, resumen='Resumen', activo=activo,
                palabras_clave='prueba', linea_tematica='sistemas_software', estado='en_revision',
            )
            return AsignacionRevision.objects.create(articulo=articulo, revisor=revisor or cls.revisor, estado=estado)

        asignar('Pendiente', 'pendiente')
        asignar('Aceptada', 'aceptada')
        evaluada = asignar('Evaluada', 'aceptada')
        Revision.objects.create(asignacion=evaluada, decision='aceptar', comentarios='Bien')
        asignar('Rechazada', 'rechazada')
        asignar('Deshabilitado', 'aceptada', activo=False)
        asignar('Ajena', 'aceptada', revisor=cls.otro)

    def consultar(self, usuario, rol='comite'):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})
        return self.client.get('/api/articulos/mis-revisiones/')

    def test_lista_solo_mis_asignaciones_con_su_estado_y_fecha_limite(self):
        respuesta = self.consultar(self.revisor)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [(r['titulo'], r['estado']) for r in respuesta.data],
            [('Pendiente', 'pendiente'), ('Aceptada', 'aceptada'), ('Evaluada', 'evaluada')],
        )
        self.assertTrue(all(r['fecha_limite'] == self.limite.fecha for r in respuesta.data))

    def test_solo_el_comite_la_consulta(self):
        self.assertEqual(self.consultar(self.revisor, 'autor').status_code, status.HTTP_403_FORBIDDEN)
