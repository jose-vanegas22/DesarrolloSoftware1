from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from apps.eventos.models import Evento, FechaLimite
from apps.usuarios.models import Usuario
from .models import Articulo, AsignacionRevision, VersionArticulo


# HU-74 (SCRUM-513): el revisor acepta o rechaza su asignacion
class ResponderAsignacionTests(APITestCase):

    def setUp(self):
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        FechaLimite.objects.create(evento=evento, etapa='postulacion', fecha=timezone.now() - timedelta(days=1))
        self.limite = FechaLimite.objects.create(evento=evento, etapa='revision', fecha=timezone.now() + timedelta(days=5))
        autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        self.articulo = Articulo.objects.create(
            evento=evento, autor_responsable=autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='en_revision',
        )
        VersionArticulo.objects.create(articulo=self.articulo, tipo='inicial', archivo='inicial.pdf')
        self.revisores = [Usuario.objects.create_user(f'r{i}@correo.com', es_comite=True) for i in range(4)]
        self.asignaciones = [AsignacionRevision.objects.create(articulo=self.articulo, revisor=r) for r in self.revisores[:3]]

    def como(self, usuario):
        self.client.force_authenticate(user=usuario, token={'rol_activo': 'comite'})

    def responder(self, usuario, **datos):
        self.como(usuario)
        return self.client.post(f'/api/articulos/{self.articulo.pk}/asignacion/', datos)

    def evaluar(self, usuario):
        self.como(usuario)
        return self.client.post(f'/api/articulos/{self.articulo.pk}/evaluacion/',
                                {'decision': 'aceptar', 'comentarios': 'Bien'})

    def test_solo_evalua_despues_de_aceptar(self):
        self.assertEqual(self.evaluar(self.revisores[0]).status_code, status.HTTP_403_FORBIDDEN)

        respuesta = self.responder(self.revisores[0], respuesta='aceptar')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.data)
        self.assertEqual(respuesta.data['estado'], 'aceptada')
        self.assertIsNotNone(respuesta.data['respondido'])
        self.assertEqual(self.evaluar(self.revisores[0]).status_code, status.HTTP_201_CREATED)

    def test_al_rechazar_exige_motivo_y_no_puede_evaluar(self):
        self.assertEqual(self.responder(self.revisores[0], respuesta='rechazar').status_code, status.HTTP_400_BAD_REQUEST)

        respuesta = self.responder(self.revisores[0], respuesta='rechazar', motivo='No es mi especialidad.')

        self.assertEqual(respuesta.data['estado'], 'rechazada')
        self.assertEqual(respuesta.data['motivo_rechazo'], 'No es mi especialidad.')
        self.assertEqual(self.evaluar(self.revisores[0]).status_code, status.HTTP_403_FORBIDDEN)

    def test_solo_responde_una_vez_y_antes_del_limite(self):
        self.responder(self.revisores[0], respuesta='aceptar')
        self.assertEqual(self.responder(self.revisores[0], respuesta='rechazar', motivo='x').status_code,
                         status.HTTP_400_BAD_REQUEST)

        FechaLimite.objects.filter(pk=self.limite.pk).update(fecha=timezone.now() - timedelta(minutes=1))
        self.assertEqual(self.responder(self.revisores[1], respuesta='aceptar').status_code, status.HTTP_400_BAD_REQUEST)

    def test_solo_el_revisor_asignado_responde(self):
        self.assertEqual(self.responder(self.revisores[3], respuesta='aceptar').status_code, status.HTTP_403_FORBIDDEN)

    def test_el_comite_ve_las_respuestas_y_reemplaza_al_que_rechazo(self):
        self.responder(self.revisores[0], respuesta='aceptar')
        self.responder(self.revisores[1], respuesta='rechazar', motivo='Sin tiempo.')
        url = f'/api/articulos/{self.articulo.pk}/revisores/'
        self.como(self.revisores[3])

        estados = {a['revisor']: (a['estado'], a['motivo_rechazo']) for a in self.client.get(url).data}
        self.assertEqual(estados[self.revisores[1].id], ('rechazada', 'Sin tiempo.'))
        self.assertEqual(estados[self.revisores[2].id], ('pendiente', ''))

        # No se puede volver a elegir a quien rechazo; si a otro miembro del comite
        repetido = [self.revisores[0].id, self.revisores[1].id, self.revisores[2].id]
        self.assertEqual(self.client.post(url, {'revisores': repetido}).status_code, status.HTTP_400_BAD_REQUEST)
        nuevo = [self.revisores[0].id, self.revisores[2].id, self.revisores[3].id]
        self.assertEqual(self.client.post(url, {'revisores': nuevo}).status_code, status.HTTP_201_CREATED)
        # La rechazada se conserva para el registro del comite
        self.assertEqual(self.articulo.asignaciones_revision.count(), 4)
        self.assertTrue(self.articulo.asignaciones_revision.filter(revisor=self.revisores[1], estado='rechazada').exists())
