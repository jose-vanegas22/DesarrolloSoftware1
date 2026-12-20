from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from io import BytesIO
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfWriter
from threading import Barrier
from unittest.mock import patch
from django.db import IntegrityError, connections, transaction
from django.test import skipUnlessDBFeature
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITestCase, APITransactionTestCase
from rest_framework_simplejwt.tokens import RefreshToken
from apps.eventos.models import Evento, FechaLimite
from apps.usuarios.models import Usuario
from .models import Articulo, AsignacionRevision, Autor, AvalCorreccion, Revision, VersionArticulo
from .services import calcular_resultado
from smtplib import SMTPException
from django.core import mail


class EvaluacionArticuloTests(APITestCase):
    def setUp(self):
        self.autor = Usuario.objects.create_user('autor@example.com', es_autor=True)
        self.revisores = [Usuario.objects.create_user(f'revisor{i}@example.com', es_comite=True) for i in range(3)]
        hoy = timezone.localdate()
        self.evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        for etapa, dias in [('postulacion', -1), ('revision', 1)]:
            FechaLimite.objects.create(evento=self.evento, etapa=etapa, fecha=timezone.now() + timedelta(days=dias))
        self.articulo = Articulo.objects.create(
            evento=self.evento, autor_responsable=self.autor, titulo='Artículo de prueba',
            resumen='Resumen', palabras_clave='prueba', linea_tematica='sistemas_software',
        )
        VersionArticulo.objects.create(articulo=self.articulo, tipo='inicial', archivo='prueba.pdf')
        self.asignaciones = [AsignacionRevision.objects.create(articulo=self.articulo, revisor=u, estado='aceptada') for u in self.revisores]
        self.url = f'/api/articulos/{self.articulo.pk}/evaluacion/'
        self.datos = {'decision': 'aceptar', 'comentarios': 'Contribución clara y bien sustentada.'}
        self.autenticar(self.revisores[0])

    def autenticar(self, usuario, rol='comite'):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})

    def test_registra_evaluacion_y_usa_revisor_autenticado(self):
        respuesta = self.client.post(self.url, {**self.datos, 'revisor': self.revisores[1].pk})
        self.assertEqual(respuesta.status_code, 201)
        self.assertEqual(Revision.objects.get().asignacion, self.asignaciones[0])
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'en_revision')

    def test_exige_autenticacion(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 401)

    def test_rechaza_comite_sin_asignacion(self):
        usuario = Usuario.objects.create_user('otro@example.com', es_comite=True)
        self.autenticar(usuario)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 403)
        self.assertFalse(Revision.objects.exists())

    def test_exige_rol_activo_comite(self):
        usuario = self.revisores[0]
        usuario.es_autor = True
        usuario.save()
        self.autenticar(usuario, 'autor')
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 403)

    def test_impide_autoevaluacion_y_coautoria(self):
        for responsable in (True, False):
            with self.subTest(responsable=responsable):
                if responsable:
                    self.articulo.autor_responsable = self.revisores[0]
                    self.articulo.save()
                else:
                    self.articulo.autor_responsable = self.autor
                    self.articulo.save()
                    Autor.objects.create(articulo=self.articulo, nombre='Coautor', afiliacion='Universidad', correo=self.revisores[0].correo.upper())
                self.assertEqual(self.client.post(self.url, self.datos).status_code, 403)

    def test_impide_evaluacion_repetida(self):
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 201)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 400)
        self.assertEqual(Revision.objects.count(), 1)

    def test_base_de_datos_impide_duplicados(self):
        Revision.objects.create(asignacion=self.asignaciones[0], **self.datos)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Revision.objects.create(asignacion=self.asignaciones[0], **self.datos)

    def test_valida_decision_y_comentarios(self):
        for datos in ({'decision': 'otra', 'comentarios': 'Texto'}, {'decision': 'aceptar', 'comentarios': '   '}, {'decision': 'rechazar'}):
            with self.subTest(datos=datos):
                self.assertEqual(self.client.post(self.url, datos).status_code, 400)
        self.assertFalse(Revision.objects.exists())

    def test_mayoria_y_tercer_voto(self):
        for decision, estado in [('aceptar', 'aceptado'), ('rechazar', 'rechazado')]:
            with self.subTest(decision=decision):
                Revision.objects.all().delete()
                self.articulo.estado = Articulo.Estado.POSTULADO
                self.articulo.save(update_fields=['estado'])
                for i, revisor in enumerate(self.revisores):
                    self.autenticar(revisor)
                    voto = decision if i < 2 else ('rechazar' if decision == 'aceptar' else 'aceptar')
                    self.assertEqual(self.client.post(self.url, {**self.datos, 'decision': voto}).status_code, 201)
                    self.articulo.refresh_from_db()
                    self.assertEqual(self.articulo.estado, 'en_revision' if i < 2 else estado)

    def test_el_detalle_explica_en_texto_por_que_no_puede_evaluar(self):
        self.evento.fechas_limite.filter(etapa='revision').update(fecha=timezone.now() - timedelta(days=1))

        motivo = self.client.get(f'/api/articulos/{self.articulo.pk}/').data['evaluacion']['motivo']

        self.assertEqual(motivo, 'La conferencia no está dentro del plazo de revisión.')

    def test_rechaza_fuera_del_plazo_o_sin_fechas(self):
        for etapa, desplazamiento in [('revision', -1), ('postulacion', 1)]:
            with self.subTest(etapa=etapa):
                fecha = self.evento.fechas_limite.get(etapa=etapa)
                original = fecha.fecha
                fecha.fecha = timezone.now() + timedelta(days=desplazamiento)
                fecha.save()
                self.assertEqual(self.client.post(self.url, self.datos).status_code, 400)
                fecha.fecha = original
                fecha.save()
        self.evento.fechas_limite.all().delete()
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 400)

    def test_rechaza_sin_pdf(self):
        self.articulo.versiones.all().delete()
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 400)

    def test_articulo_y_evento_inactivos(self):
        self.evento.activo = False
        self.evento.save()
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 400)
        self.articulo.activo = False
        self.articulo.save()
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 404)

    def test_detalle_muestra_pdf_y_solo_revision_propia(self):
        url = f'/api/articulos/{self.articulo.pk}/'
        respuesta = self.client.get(url)
        self.assertEqual(respuesta.status_code, 200)
        self.assertTrue(respuesta.data['evaluacion']['puede_evaluar'])
        self.client.post(self.url, self.datos)
        respuesta = self.client.get(url)
        self.assertFalse(respuesta.data['evaluacion']['puede_evaluar'])
        self.assertEqual(respuesta.data['evaluacion']['revision']['decision'], 'aceptar')
        self.autenticar(self.revisores[1])
        self.assertIsNone(self.client.get(url).data['evaluacion']['revision'])

    def test_detalle_y_lista_del_autor_siguen_disponibles(self):
        self.autenticar(self.autor, 'autor')
        respuesta = self.client.get(f'/api/articulos/{self.articulo.pk}/')
        self.assertEqual(respuesta.status_code, 200)
        self.assertFalse(respuesta.data['evaluacion']['puede_evaluar'])
        self.assertEqual(len(self.client.get('/api/articulos/').data), 1)


        # HU-18: pruebas del calculo del resultado con las tres evaluaciones
    def test_resultado_de_las_ocho_combinaciones_de_votos(self):
        for votos in product(('aceptar', 'rechazar'), repeat=3):
            with self.subTest(votos=votos):
                Revision.objects.all().delete()
                self.articulo.estado = Articulo.Estado.POSTULADO
                self.articulo.save(update_fields=['estado'])
                for indice, voto in enumerate(votos):
                    self.autenticar(self.revisores[indice])
                    respuesta = self.client.post(self.url, {**self.datos, 'decision': voto})
                    self.assertEqual(respuesta.status_code, 201, respuesta.data)
                    self.articulo.refresh_from_db()
                    esperado = 'en_revision' if indice < 2 else (
                        'aceptado' if votos.count('aceptar') >= 2 else 'rechazado'
                    )
                    self.assertEqual(self.articulo.estado, esperado)
                    self.assertEqual(Revision.objects.filter(asignacion__articulo=self.articulo).count(), indice + 1)

    def test_calculo_sin_evaluaciones_no_decide(self):
        self.articulo.estado = Articulo.Estado.EN_REVISION
        self.articulo.save(update_fields=['estado'])
        self.assertIsNone(calcular_resultado(self.articulo))
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.EN_REVISION)

    def test_recalculo_no_modifica_resultado_final(self):
        for revisor in self.revisores:
            self.autenticar(revisor)
            self.assertEqual(self.client.post(self.url, self.datos).status_code, 201)
        # El servicio debe leer el estado persistido, aunque reciba una instancia desactualizada.
        self.articulo.estado = Articulo.Estado.EN_REVISION
        self.assertIsNone(calcular_resultado(self.articulo))
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.ACEPTADO)

    def test_fallo_del_calculo_revierte_la_tercera_evaluacion(self):
        for revisor in self.revisores[:2]:
            self.autenticar(revisor)
            self.assertEqual(self.client.post(self.url, self.datos).status_code, 201)
        self.autenticar(self.revisores[2])
        with patch('apps.articulos.services.calcular_resultado', side_effect=RuntimeError('Fallo de prueba')):
            with self.assertRaises(RuntimeError):
                self.client.post(self.url, self.datos)
        self.assertEqual(Revision.objects.count(), 2)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.EN_REVISION)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 201)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.ACEPTADO)

    def test_no_se_registra_un_cuarto_voto(self):
        for revisor in self.revisores:
            self.autenticar(revisor)
            self.assertEqual(self.client.post(self.url, self.datos).status_code, 201)
        extra = Usuario.objects.create_user('extra@example.com', es_comite=True)
        AsignacionRevision.objects.create(articulo=self.articulo, revisor=extra, estado='aceptada')
        self.autenticar(extra)
        self.assertEqual(self.client.post(self.url, {**self.datos, 'decision': 'rechazar'}).status_code, 400)
        self.assertEqual(Revision.objects.count(), 3)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.ACEPTADO)

    def test_no_cuenta_votos_de_otro_articulo(self):
        otro = Articulo.objects.create(
            evento=self.evento, autor_responsable=self.autor, titulo='Otro artículo',
            resumen='Resumen', palabras_clave='prueba', linea_tematica='sistemas_software',
        )
        for revisor in self.revisores:
            asignacion = AsignacionRevision.objects.create(articulo=otro, revisor=revisor, estado='aceptada')
            Revision.objects.create(asignacion=asignacion, **self.datos)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 201)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.EN_REVISION)

    # ---- Correo de decision (HU-77) ----

    def votar(self, decisiones):
        for revisor, decision in zip(self.revisores, decisiones):
            self.autenticar(revisor)
            self.client.post(self.url, {**self.datos, 'decision': decision})

    def test_correo_a_los_autores_cuando_el_articulo_es_aceptado(self):
        Autor.objects.create(articulo=self.articulo, nombre='Coautora', afiliacion='Univalle', correo='coautora@example.com')
        FechaLimite.objects.create(evento=self.evento, etapa='version_corregida', fecha=timezone.now() + timedelta(days=10))

        with self.captureOnCommitCallbacks(execute=True):
            self.votar(['aceptar', 'aceptar', 'rechazar'])

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(set(correo.to), {'autor@example.com', 'coautora@example.com'})
        self.assertIn('fue aceptado', correo.body)
        self.assertIn('versión corregida', correo.body)
        self.assertIn('Fecha límite', correo.body)
        for revisor in self.revisores:
            self.assertNotIn(revisor.correo, correo.body)

    def test_correo_a_los_autores_cuando_el_articulo_es_rechazado(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.votar(['rechazar', 'rechazar', 'aceptar'])

        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('no fue aceptado', mail.outbox[0].body)
        self.assertNotIn('Fecha límite', mail.outbox[0].body)

    def test_no_envia_correo_antes_de_la_tercera_evaluacion(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.votar(['aceptar', 'aceptar'])

        self.assertEqual(len(mail.outbox), 0)

    def test_la_decision_queda_registrada_si_falla_el_correo(self):
        with patch('apps.articulos.services.send_mail', side_effect=SMTPException):
            with self.captureOnCommitCallbacks(execute=True):
                self.votar(['aceptar', 'aceptar', 'aceptar'])

        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'aceptado')



# HU-13 (SCRUM-24): el autor modifica los datos de su articulo durante las etapas permitidas.
# SCRUM-352: verifica los casos en que la edicion se permite y en los que se bloquea.
class EditarArticuloTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.autor = Usuario.objects.create_user('autor@correo.com', 'clave12345', nombres='Ana', apellidos='Autora', es_autor=True)
        cls.otro_autor = Usuario.objects.create_user('otro@correo.com', 'clave12345', nombres='Otro', apellidos='Autor', es_autor=True)
        cls.comite = Usuario.objects.create_user('comite@correo.com', 'clave12345', nombres='Carlos', apellidos='Comite', es_comite=True)
        cls.administrador = Usuario.objects.create_user('admin@correo.com', 'clave12345', nombres='Ada', apellidos='Admin', es_administrador=True)
        cls.autor_y_comite = Usuario.objects.create_user('ambos@correo.com', 'clave12345', nombres='Beto', apellidos='Ambos', es_autor=True, es_comite=True)

        hoy = timezone.localdate()
        cls.evento_abierto = Evento.objects.create(nombre='Conferencia abierta', fecha_inicio=hoy + timedelta(days=60), fecha_fin=hoy + timedelta(days=64))
        FechaLimite.objects.create(evento=cls.evento_abierto, etapa=FechaLimite.Etapa.POSTULACION, fecha=timezone.now() + timedelta(days=10))

        cls.evento_cerrado = Evento.objects.create(nombre='Conferencia cerrada', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34))
        FechaLimite.objects.create(evento=cls.evento_cerrado, etapa=FechaLimite.Etapa.POSTULACION, fecha=timezone.now() - timedelta(days=1))

    def setUp(self):
        self.articulo = self.crear_articulo(self.autor, self.evento_abierto)

    def crear_articulo(self, autor, evento, **extra):
        articulo = Articulo.objects.create(
            evento=evento,
            autor_responsable=autor,
            titulo='Titulo original',
            resumen='Resumen original',
            palabras_clave='uno, dos',
            linea_tematica=Articulo.LineaTematica.SISTEMAS_INTELIGENTES,
            **extra,
        )
        Autor.objects.create(articulo=articulo, nombre=f'{autor.nombres} {autor.apellidos}', afiliacion='Univalle', correo=autor.correo)
        return articulo

    # Inicia sesion con el rol activo indicado, igual que hace el login real
    def iniciar_sesion(self, usuario, rol):
        refresh = RefreshToken.for_user(usuario)
        refresh['rol_activo'] = rol
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def editar(self, articulo, datos):
        return self.client.patch(f'/api/articulos/{articulo.id}/', datos, format='json')

    def assertSinCambios(self, articulo):
        articulo.refresh_from_db()
        self.assertEqual(articulo.titulo, 'Titulo original')
        self.assertEqual(articulo.resumen, 'Resumen original')

    # ---- Edicion permitida ----

    def test_autor_responsable_edita_su_articulo_con_postulacion_abierta(self):
        self.iniciar_sesion(self.autor, 'autor')
        respuesta = self.editar(self.articulo, {
            'titulo': 'Titulo corregido',
            'resumen': 'Resumen corregido',
            'palabras_clave': 'tres, cuatro',
            'linea_tematica': Articulo.LineaTematica.SISTEMAS_SOFTWARE,
        })

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.data)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.titulo, 'Titulo corregido')
        self.assertEqual(self.articulo.resumen, 'Resumen corregido')
        self.assertEqual(self.articulo.palabras_clave, 'tres, cuatro')
        self.assertEqual(self.articulo.linea_tematica, Articulo.LineaTematica.SISTEMAS_SOFTWARE)

    def test_patch_parcial_solo_cambia_los_campos_enviados(self):
        self.iniciar_sesion(self.autor, 'autor')
        respuesta = self.editar(self.articulo, {'titulo': 'Solo cambia el titulo'})

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.data)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.titulo, 'Solo cambia el titulo')
        self.assertEqual(self.articulo.resumen, 'Resumen original')
        self.assertEqual(self.articulo.palabras_clave, 'uno, dos')

    def test_usuario_con_varios_roles_edita_con_rol_activo_autor(self):
        articulo = self.crear_articulo(self.autor_y_comite, self.evento_abierto)
        self.iniciar_sesion(self.autor_y_comite, 'autor')
        respuesta = self.editar(articulo, {'titulo': 'Titulo corregido'})

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK, respuesta.data)

    # ---- Edicion bloqueada ----

    def test_otro_autor_no_puede_editar_un_articulo_ajeno(self):
        self.iniciar_sesion(self.otro_autor, 'autor')
        respuesta = self.editar(self.articulo, {'titulo': 'Intento ajeno'})

        # 404 si el articulo ajeno ni siquiera es visible para el autor (como en el detalle), o 403
        self.assertIn(respuesta.status_code, (status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND))
        self.assertSinCambios(self.articulo)

    def test_no_se_puede_editar_con_la_postulacion_cerrada(self):
        articulo = self.crear_articulo(self.autor, self.evento_cerrado)
        self.iniciar_sesion(self.autor, 'autor')
        respuesta = self.editar(articulo, {'titulo': 'Fuera de plazo'})

        self.assertIn(respuesta.status_code, (status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN))
        self.assertSinCambios(articulo)

    def test_no_se_puede_editar_si_la_conferencia_no_tiene_fecha_de_postulacion(self):
        evento = Evento.objects.create(nombre='Sin fechas', fecha_inicio=timezone.localdate(), fecha_fin=timezone.localdate())
        articulo = self.crear_articulo(self.autor, evento)
        self.iniciar_sesion(self.autor, 'autor')
        respuesta = self.editar(articulo, {'titulo': 'Sin plazo configurado'})

        self.assertIn(respuesta.status_code, (status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN))
        self.assertSinCambios(articulo)

    def test_comite_no_puede_editar_articulos(self):
        self.iniciar_sesion(self.comite, 'comite')
        respuesta = self.editar(self.articulo, {'titulo': 'Cambio del comite'})

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)
        self.assertSinCambios(self.articulo)

    def test_administrador_no_puede_editar_articulos(self):
        self.iniciar_sesion(self.administrador, 'administrador')
        respuesta = self.editar(self.articulo, {'titulo': 'Cambio del administrador'})

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)
        self.assertSinCambios(self.articulo)

    def test_autor_con_rol_activo_comite_no_puede_editar_su_articulo(self):
        articulo = self.crear_articulo(self.autor_y_comite, self.evento_abierto)
        self.iniciar_sesion(self.autor_y_comite, 'comite')
        respuesta = self.editar(articulo, {'titulo': 'Con el rol equivocado'})

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)
        self.assertSinCambios(articulo)

    def test_sin_sesion_no_se_puede_editar(self):
        respuesta = self.editar(self.articulo, {'titulo': 'Anonimo'})

        self.assertEqual(respuesta.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertSinCambios(self.articulo)

    def test_articulo_deshabilitado_no_se_puede_editar(self):
        articulo = self.crear_articulo(self.autor, self.evento_abierto, activo=False)
        self.iniciar_sesion(self.autor, 'autor')
        respuesta = self.editar(articulo, {'titulo': 'Deshabilitado'})

        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertSinCambios(articulo)

    def test_el_autor_no_puede_cambiar_el_estado(self):
        self.iniciar_sesion(self.autor, 'autor')
        self.editar(self.articulo, {'estado': Articulo.Estado.ACEPTADO})

        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, Articulo.Estado.POSTULADO)

    def test_datos_invalidos_se_rechazan(self):
        self.iniciar_sesion(self.autor, 'autor')
        respuesta = self.editar(self.articulo, {'titulo': '', 'linea_tematica': 'no_existe'})

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('titulo', respuesta.data)
        self.assertIn('linea_tematica', respuesta.data)
        self.assertSinCambios(self.articulo)


# HU-15 (SCRUM-26): endpoint, permisos e irreversibilidad (SCRUM-423, SCRUM-424, SCRUM-425),
# ausencia en consultas y detalle (SCRUM-429), y rechazo de autores (SCRUM-430).
class DeshabilitarArticuloTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        cls.autor = Usuario.objects.create_user('autor@prueba.com', 'clave12345', es_autor=True)
        cls.comite = Usuario.objects.create_user('comite@prueba.com', 'clave12345', es_comite=True)
        cls.administrador = Usuario.objects.create_user('admin@prueba.com', 'clave12345', es_administrador=True)
        cls.autor_y_comite = Usuario.objects.create_user('ambos@prueba.com', 'clave12345', es_autor=True, es_comite=True)
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(nombre='Conferencia de prueba', fecha_inicio=hoy, fecha_fin=hoy)
        FechaLimite.objects.create(evento=cls.evento, etapa=FechaLimite.Etapa.POSTULACION, fecha=timezone.now() + timedelta(days=1))

    def setUp(self):
        datos = {
            'evento': self.evento,
            'autor_responsable': self.autor,
            'resumen': 'Resumen de prueba',
            'palabras_clave': 'prueba',
            'linea_tematica': Articulo.LineaTematica.SISTEMAS_SOFTWARE,
        }
        self.articulo = Articulo.objects.create(titulo='Articulo para retirar', **datos)
        self.otro_articulo = Articulo.objects.create(titulo='Articulo que sigue visible', **datos)
        self.autor_articulo = Autor.objects.create(
            articulo=self.articulo, nombre='Autora', afiliacion='Univalle', correo=self.autor.correo,
        )
        # Una referencia basta para verificar conservacion; no sube archivos a Supabase.
        self.version = VersionArticulo.objects.create(
            articulo=self.articulo, tipo=VersionArticulo.Tipo.INICIAL, archivo='pruebas/inicial.pdf',
        )
        self.detalle = f'/api/articulos/{self.articulo.id}/'
        self.endpoint = f'{self.detalle}deshabilitar/'

    def iniciar_sesion(self, usuario, rol):
        refresh = RefreshToken.for_user(usuario)
        refresh['rol_activo'] = rol
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def deshabilitar_como_comite(self):
        self.iniciar_sesion(self.comite, 'comite')
        respuesta = self.client.post(self.endpoint)
        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)

    def test_comite_deshabilita_sin_borrar_datos_asociados(self):
        self.deshabilitar_como_comite()
        self.articulo.refresh_from_db()
        self.assertFalse(self.articulo.activo)
        self.assertEqual(self.articulo.estado, Articulo.Estado.POSTULADO)
        self.assertTrue(Autor.objects.filter(pk=self.autor_articulo.pk).exists())
        self.assertTrue(VersionArticulo.objects.filter(pk=self.version.pk).exists())
        self.otro_articulo.refresh_from_db()
        self.assertTrue(self.otro_articulo.activo)

    def test_administrador_puede_deshabilitar(self):
        self.iniciar_sesion(self.administrador, 'administrador')
        respuesta = self.client.post(self.endpoint)
        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.articulo.refresh_from_db()
        self.assertFalse(self.articulo.activo)

    def test_autor_recibe_403_incluso_si_tiene_otro_rol(self):
        for usuario in (self.autor, self.autor_y_comite):
            with self.subTest(usuario=usuario.correo):
                self.iniciar_sesion(usuario, 'autor')
                respuesta = self.client.post(self.endpoint)
                self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)
                self.articulo.refresh_from_db()
                self.assertTrue(self.articulo.activo)

    def test_usuario_multirrol_puede_deshabilitar_con_rol_comite(self):
        self.iniciar_sesion(self.autor_y_comite, 'comite')
        respuesta = self.client.post(self.endpoint)
        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        self.articulo.refresh_from_db()
        self.assertFalse(self.articulo.activo)

    def test_sin_sesion_recibe_401(self):
        respuesta = self.client.post(self.endpoint)
        self.assertEqual(respuesta.status_code, status.HTTP_401_UNAUTHORIZED)
        self.articulo.refresh_from_db()
        self.assertTrue(self.articulo.activo)

    def test_sin_rol_activo_recibe_403(self):
        self.iniciar_sesion(self.autor_y_comite, None)
        respuesta = self.client.post(self.endpoint)
        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)
        self.articulo.refresh_from_db()
        self.assertTrue(self.articulo.activo)

    def test_deshabilitado_no_aparece_en_consultas_ni_detalle_para_ningun_rol(self):
        self.deshabilitar_como_comite()
        for usuario, rol in ((self.autor, 'autor'), (self.comite, 'comite'), (self.administrador, 'administrador')):
            with self.subTest(rol=rol):
                self.iniciar_sesion(usuario, rol)
                respuesta = self.client.get('/api/articulos/')
                self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
                self.assertEqual([articulo['id'] for articulo in respuesta.data], [self.otro_articulo.id])
                filtrada = self.client.get('/api/articulos/', {'buscar': self.articulo.titulo})
                self.assertEqual(filtrada.status_code, status.HTTP_200_OK)
                self.assertEqual(filtrada.data, [])
                detalle = self.client.get(self.detalle)
                self.assertEqual(detalle.status_code, status.HTTP_404_NOT_FOUND)

    def test_no_se_puede_reactivar_mediante_edicion(self):
        self.deshabilitar_como_comite()
        for usuario, rol in ((self.autor, 'autor'), (self.comite, 'comite'), (self.administrador, 'administrador')):
            with self.subTest(rol=rol):
                self.iniciar_sesion(usuario, rol)
                respuesta = self.client.patch(self.detalle, {'activo': True}, format='json')
                esperado = status.HTTP_404_NOT_FOUND if rol == 'autor' else status.HTTP_403_FORBIDDEN
                self.assertEqual(respuesta.status_code, esperado)
                self.articulo.refresh_from_db()
                self.assertFalse(self.articulo.activo)

    def test_repetir_accion_no_reactiva_el_articulo(self):
        self.deshabilitar_como_comite()
        respuesta = self.client.post(self.endpoint, {'activo': True}, format='json')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.articulo.refresh_from_db()
        self.assertFalse(self.articulo.activo)

    def test_articulo_inexistente_devuelve_404(self):
        self.iniciar_sesion(self.comite, 'comite')
        respuesta = self.client.post('/api/articulos/0/deshabilitar/')
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)



class FiltroConferenciaTests(APITestCase):
    def setUp(self):
        comite = Usuario.objects.create_user('comite@b.co', 'ClaveSegura123', nombres='C', apellidos='O', es_comite=True)
        autor = Usuario.objects.create_user('autor@b.co', 'ClaveSegura123', nombres='A', apellidos='U', es_autor=True)
        self.evento1 = Evento.objects.create(nombre='Uno', fecha_inicio='2027-03-01', fecha_fin='2027-03-05')
        evento2 = Evento.objects.create(nombre='Dos', fecha_inicio='2027-04-01', fecha_fin='2027-04-05')
        datos = {'autor_responsable': autor, 'resumen': 'R', 'palabras_clave': 'P', 'linea_tematica': 'sistemas_inteligentes'}
        Articulo.objects.create(evento=self.evento1, titulo='IA uno', **datos)
        Articulo.objects.create(evento=self.evento1, titulo='Redes', estado=Articulo.Estado.EN_REVISION, **datos)
        Articulo.objects.create(evento=evento2, titulo='IA dos', **datos)
        token = RefreshToken.for_user(comite)
        token['rol_activo'] = 'comite'
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token.access_token}')

    def titulos(self, filtros):
        respuesta = self.client.get('/api/articulos/', filtros)
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        return sorted(articulo['titulo'] for articulo in respuesta.data)

    def test_filtra_por_conferencia(self):
        self.assertEqual(self.titulos({'evento': self.evento1.id}), ['IA uno', 'Redes'])

    def test_combina_con_titulo_y_estado(self):
        self.assertEqual(self.titulos({'evento': self.evento1.id, 'buscar': 'IA'}), ['IA uno'])
        self.assertEqual(self.titulos({'evento': self.evento1.id, 'estado': 'en_revision'}), ['Redes'])

    def test_valor_invalido_no_falla(self):
        self.assertEqual(len(self.titulos({'evento': 'abc'})), 3)


# HU-62: integracion de API, permisos, persistencia y mayoria por version.
class AvalCorreccionTests(APITestCase):
    def setUp(self):
        self.autor = Usuario.objects.create_user('autor@aval.test', es_autor=True)
        self.revisores = [Usuario.objects.create_user(f'r{i}@aval.test', es_comite=True) for i in range(3)]
        hoy = timezone.localdate()
        self.evento = Evento.objects.create(nombre='Conferencia aval', fecha_inicio=hoy, fecha_fin=hoy)
        self.articulo = Articulo.objects.create(
            evento=self.evento, autor_responsable=self.autor, titulo='Correccion',
            resumen='Resumen', palabras_clave='pruebas', linea_tematica='sistemas_software', estado='aceptado',
        )
        self.inicial = VersionArticulo.objects.create(articulo=self.articulo, tipo='inicial', archivo='inicial.pdf')
        self.version = VersionArticulo.objects.create(articulo=self.articulo, tipo='corregida', archivo='corregida.pdf')
        self.asignaciones = [AsignacionRevision.objects.create(articulo=self.articulo, revisor=u, estado='aceptada') for u in self.revisores]
        # El aval debe coexistir con las evaluaciones iniciales ya registradas.
        for a in self.asignaciones:
            Revision.objects.create(asignacion=a, version=self.inicial, decision='aceptar', comentarios='Inicial aceptada')
        self.url = f'/api/articulos/{self.articulo.pk}/aval-correccion/'
        self.consulta = f'/api/articulos/{self.articulo.pk}/avales-correccion/'
        self.datos = {'version': self.version.pk, 'decision': 'avala', 'comentarios': 'Correcciones atendidas'}
        self.autenticar(self.revisores[0])

    def autenticar(self, usuario, rol='comite'):
        token = RefreshToken.for_user(usuario).access_token
        token['rol_activo'] = rol
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

    def votar(self, indice, decision='avala', **datos):
        self.autenticar(self.revisores[indice])
        return self.client.post(self.url, {**self.datos, 'decision': decision, **datos}, format='json')

    def test_guarda_version_comentario_fecha_y_revisor_del_token(self):
        respuesta = self.votar(0, asignacion=self.asignaciones[1].pk, revisor=self.revisores[1].pk)
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        aval = AvalCorreccion.objects.get()
        self.assertEqual(aval.asignacion, self.asignaciones[0])
        self.assertEqual(aval.version, self.version)
        self.assertEqual(aval.comentarios, self.datos['comentarios'])
        self.assertIsNotNone(aval.creado)
        self.assertEqual(Revision.objects.count(), 3)
        self.assertEqual(set(respuesta.data), {'id', 'version', 'decision', 'comentarios', 'creado'})

    def test_mayoria_en_las_ocho_combinaciones_y_tercer_voto(self):
        for votos in product(('avala', 'no_avala'), repeat=3):
            with self.subTest(votos=votos):
                AvalCorreccion.objects.all().delete()
                self.articulo.estado = 'aceptado'
                self.articulo.save()
                for i, voto in enumerate(votos):
                    self.assertEqual(self.votar(i, voto).status_code, 201)
                    self.articulo.refresh_from_db()
                    emitidos = votos[:i + 1]
                    esperado = ('correccion_avalada' if emitidos.count('avala') >= 2 else
                                'correccion_no_avalada' if emitidos.count('no_avala') >= 2 else 'aceptado')
                    self.assertEqual(self.articulo.estado, esperado)

    def test_no_permite_duplicar_ni_cambiar_un_voto(self):
        self.assertEqual(self.votar(0).status_code, 201)
        self.assertEqual(self.votar(0, 'no_avala').status_code, 400)
        self.assertEqual(AvalCorreccion.objects.count(), 1)
        self.assertEqual(AvalCorreccion.objects.get().decision, 'avala')

    def test_avisa_a_los_autores_solo_cuando_cambia_el_estado(self):
        for i, voto in enumerate(('no_avala', 'no_avala', 'avala')):
            with self.captureOnCommitCallbacks(execute=True):
                self.votar(i, voto)
        # El primer voto no decide y el tercero no cambia el estado: un solo correo
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.autor.correo])
        self.assertIn('no recibió el aval', mail.outbox[0].body)

    def test_restriccion_de_base_impide_duplicados(self):
        self.votar(0)
        with self.assertRaises(IntegrityError), transaction.atomic():
            AvalCorreccion.objects.create(asignacion=self.asignaciones[0], version=self.version,
                                          decision='no_avala', comentarios='Duplicado')

    def test_valida_decision_comentario_y_version(self):
        casos = [dict(self.datos, decision='aceptar'), dict(self.datos, comentarios='  '),
                 dict(self.datos, version=0), dict(self.datos, version='texto')]
        casos += [{k: v for k, v in self.datos.items() if k != campo} for campo in self.datos]
        for datos in casos:
            with self.subTest(datos=datos):
                self.assertEqual(self.client.post(self.url, datos, format='json').status_code, 400)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_exige_sesion_y_rol_activo_comite(self):
        self.client.credentials()
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 401)
        self.assertEqual(self.client.get(self.consulta).status_code, 401)
        self.revisores[0].es_autor = True
        self.revisores[0].save()
        self.autenticar(self.revisores[0], 'autor')
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 403)
        admin = Usuario.objects.create_user('admin@aval.test', es_administrador=True)
        self.autenticar(admin, 'administrador')
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 403)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_rechaza_revisor_no_asignado(self):
        otro = Usuario.objects.create_user('otro@aval.test', es_comite=True)
        self.autenticar(otro)
        self.assertEqual(self.client.post(self.url, self.datos).status_code, 403)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_rechaza_autor_y_coautor_aunque_esten_asignados(self):
        for responsable in (True, False):
            with self.subTest(responsable=responsable):
                self.articulo.autor_responsable = self.revisores[0] if responsable else self.autor
                self.articulo.save()
                if not responsable:
                    Autor.objects.create(articulo=self.articulo, nombre='Coautor', afiliacion='Universidad',
                                         correo=self.revisores[0].correo.upper())
                self.assertEqual(self.votar(0).status_code, 403)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_exige_tres_revisores(self):
        Revision.objects.filter(asignacion=self.asignaciones[2]).delete()
        self.asignaciones[2].delete()
        self.assertEqual(self.votar(0).status_code, 400)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_rechaza_articulo_fuera_de_la_etapa(self):
        for estado in ('postulado', 'en_revision', 'rechazado', 'aprobado_publicacion'):
            with self.subTest(estado=estado):
                self.articulo.estado = estado
                self.articulo.save()
                self.assertEqual(self.votar(0).status_code, 400)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_rechaza_conferencia_inactiva_y_articulo_deshabilitado(self):
        self.evento.activo = False
        self.evento.save()
        self.assertEqual(self.votar(0).status_code, 403)
        self.articulo.activo = False
        self.articulo.save()
        self.assertEqual(self.votar(0).status_code, 404)
        self.assertEqual(self.client.get(self.consulta).status_code, 404)

    def test_rechaza_sin_corregida_y_pdf_vacio(self):
        self.version.archivo = ''
        self.version.save()
        self.assertEqual(self.votar(0).status_code, 400)
        self.version.delete()
        self.assertEqual(self.votar(0).status_code, 400)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_rechaza_version_inicial_final_ajena_o_inexistente(self):
        ajeno = Articulo.objects.create(evento=self.evento, autor_responsable=self.autor, titulo='Ajeno',
                                       resumen='Resumen', palabras_clave='test', linea_tematica='sistemas_software')
        version_ajena = VersionArticulo.objects.create(articulo=ajeno, tipo='corregida', archivo='ajena.pdf')
        final = VersionArticulo.objects.create(articulo=self.articulo, tipo='final', archivo='final.pdf')
        for pk in (self.inicial.pk, final.pk, version_ajena.pk, 999999):
            with self.subTest(version=pk):
                self.assertEqual(self.votar(0, version=pk).status_code, 400)
        self.assertFalse(AvalCorreccion.objects.exists())

    def test_nueva_entrega_conserva_historial_y_no_mezcla_votos(self):
        self.votar(0)
        self.votar(1)
        nueva = VersionArticulo.objects.create(articulo=self.articulo, tipo='corregida', archivo='nueva.pdf')
        self.assertEqual(self.votar(2).status_code, 400)  # Pantalla con PDF anterior.
        self.assertEqual(self.votar(0, version=nueva.pk).status_code, 201)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'aceptado')
        self.assertEqual(self.version.avales.count(), 2)
        self.assertEqual(nueva.avales.count(), 1)
        self.autenticar(self.autor, 'autor')
        respuesta = self.client.get(self.consulta)
        self.assertEqual(len(respuesta.data), 1)
        self.assertEqual(respuesta.data[0]['version'], nueva.pk)

    def test_autor_consulta_resultado_y_comentarios_sin_identidades(self):
        self.votar(0)
        self.votar(1)
        self.autenticar(self.autor, 'autor')
        respuesta = self.client.get(self.consulta)
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(len(respuesta.data), 2)
        for dato in respuesta.data:
            self.assertEqual(set(dato), {'id', 'version', 'decision', 'comentarios', 'creado'})
        detalle = self.client.get(f'/api/articulos/{self.articulo.pk}/')
        self.assertEqual(detalle.data['estado'], 'correccion_avalada')
        otro = Usuario.objects.create_user('ajeno@aval.test', es_autor=True)
        self.autenticar(otro, 'autor')
        self.assertEqual(self.client.get(self.consulta).status_code, 404)

    def test_oculta_votos_hasta_que_revisor_entregue_su_aval(self):
        self.votar(0)
        self.autenticar(self.revisores[1])
        self.assertEqual(self.client.get(self.consulta).status_code, 403)
        self.votar(1)
        self.assertEqual(len(self.client.get(self.consulta).data), 2)

    def test_autor_sin_corregida_consulta_lista_vacia(self):
        self.version.delete()
        self.autenticar(self.autor, 'autor')
        self.assertEqual(self.client.get(self.consulta).data, [])

    def test_todos_los_estados_caben_y_se_muestran_en_resumen(self):
        self.autenticar(self.autor, 'autor')
        for estado in Articulo.Estado.values:
            with self.subTest(estado=estado):
                self.articulo.estado = estado
                self.articulo.full_clean()
                self.articulo.save()
                respuesta = self.client.get('/api/articulos/resumen/')
                self.assertEqual(respuesta.status_code, 200)
                self.assertEqual(respuesta.data['totales'][estado], 1)


class AvalCorreccionConcurrenteTests(APITransactionTestCase):
    @skipUnlessDBFeature('has_select_for_update')
    def test_votos_simultaneos_conservan_mayoria_y_rechazan_duplicado(self):
        autor = Usuario.objects.create_user('autor@concurrencia.test', es_autor=True)
        revisores = [Usuario.objects.create_user(f'r{i}@concurrencia.test', es_comite=True) for i in range(3)]
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Concurrencia', fecha_inicio=hoy, fecha_fin=hoy)
        articulo = Articulo.objects.create(
            evento=evento, autor_responsable=autor, titulo='Aval concurrente',
            resumen='Resumen', palabras_clave='pruebas', linea_tematica='sistemas_software', estado='aceptado',
        )
        version = VersionArticulo.objects.create(articulo=articulo, tipo='corregida', archivo='corregida.pdf')
        for usuario in revisores:
            AsignacionRevision.objects.create(articulo=articulo, revisor=usuario, estado='aceptada')
        url = f'/api/articulos/{articulo.pk}/aval-correccion/'
        datos = {'version': version.pk, 'decision': 'avala', 'comentarios': 'Correccion atendida'}

        for indices, codigos, estado in (
            ((0, 1), [201, 201], 'correccion_avalada'),
            ((0, 0), [201, 400], 'aceptado'),
        ):
            with self.subTest(revisores=indices):
                AvalCorreccion.objects.all().delete()
                articulo.estado = 'aceptado'
                articulo.save()
                barrera = Barrier(2, timeout=10)

                def votar(indice):
                    # Cada hilo usa su propia conexion y peticion HTTP.
                    try:
                        cliente = APIClient()
                        cliente.force_authenticate(user=revisores[indice], token={'rol_activo': 'comite'})
                        barrera.wait()
                        return cliente.post(url, datos, format='json').status_code
                    finally:
                        connections.close_all()

                with ThreadPoolExecutor(max_workers=2) as ejecutor:
                    respuestas = list(ejecutor.map(votar, indices))
                self.assertEqual(sorted(respuestas), codigos)
                self.assertEqual(AvalCorreccion.objects.count(), codigos.count(201))
                articulo.refresh_from_db()
                self.assertEqual(articulo.estado, estado)


class EntregarVersionCorregidaTests(APITestCase):
    def setUp(self):
        self.autor = Usuario.objects.create_user('autor@corregida.test', es_autor=True, es_comite=True)
        hoy = timezone.localdate()
        evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        self.limite = FechaLimite.objects.create(
            evento=evento, etapa='version_corregida', fecha=timezone.now() + timedelta(days=1),
        )
        self.articulo = Articulo.objects.create(evento=evento, autor_responsable=self.autor, titulo='Articulo',
                                                linea_tematica='sistemas_software', estado='aceptado')
        self.detalle = f'/api/articulos/{self.articulo.pk}/'
        self.url = self.detalle + 'version-corregida/'
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})
        pdf = BytesIO()
        escritor = PdfWriter()
        escritor.add_blank_page(width=300, height=400)
        escritor.write(pdf)
        self.pdf = pdf.getvalue()

    def entregar(self, contenido=None, nombre='articulo.pdf'):
        archivo = SimpleUploadedFile(nombre, self.pdf if contenido is None else contenido)
        return self.client.post(self.url, {'archivo': archivo}, format='multipart')

    def test_reentrega_exige_nuevos_avales_y_conserva_el_historial(self):
        self.assertIsNone(self.client.get(self.detalle).data['version_corregida_vigente'])
        primera = self.entregar()
        self.assertEqual(primera.status_code, 201, primera.data)
        self.assertEqual(primera.data['tipo'], 'corregida')
        anterior = VersionArticulo.objects.get(pk=primera.data['id'])
        evaluadores = [Usuario.objects.create_user(f'r{i}@corregida.test', es_comite=True) for i in range(3)]
        for revisor in evaluadores:
            AsignacionRevision.objects.create(articulo=self.articulo, revisor=revisor, estado='aceptada')
        voto = {'version': anterior.pk, 'decision': 'avala', 'comentarios': 'Conforme'}
        for revisor in evaluadores[:2]:
            self.client.force_authenticate(user=revisor, token={'rol_activo': 'comite'})
            self.assertEqual(self.client.post(self.detalle + 'aval-correccion/', voto).status_code, 201)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'correccion_avalada')
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})
        segunda = self.entregar()
        self.assertEqual(segunda.status_code, 201, segunda.data)
        nueva = VersionArticulo.objects.get(pk=segunda.data['id'])
        self.assertNotEqual(anterior.archivo.name, nueva.archivo.name)
        for version in (anterior, nueva):
            with version.archivo.open('rb') as archivo:
                self.assertEqual(archivo.read(), self.pdf)
        detalle = self.client.get(self.detalle).data
        self.assertEqual(detalle['version_corregida_vigente'], nueva.pk)
        self.assertEqual(detalle['estado'], 'aceptado')
        self.assertEqual(anterior.avales.count(), 2)
        self.assertFalse(nueva.avales.exists())
        self.client.force_authenticate(user=evaluadores[2], token={'rol_activo': 'comite'})
        self.assertEqual(self.client.post(self.detalle + 'aval-correccion/', voto).status_code, 400)
        self.assertEqual(self.client.post(self.detalle + 'aval-correccion/', {**voto, 'version': nueva.pk}).status_code, 201)

    def test_exige_autor_responsable_y_rol_activo(self):
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'comite'})
        self.assertEqual(self.entregar().status_code, 403)
        otro = Usuario.objects.create_user('otro@corregida.test', es_autor=True)
        self.client.force_authenticate(user=otro, token={'rol_activo': 'autor'})
        self.assertEqual(self.entregar().status_code, 404)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.entregar().status_code, 401)
        self.assertFalse(self.articulo.versiones.exists())

    def test_plazo_de_correccion_estricto_y_obligatorio(self):
        with patch('apps.articulos.services.timezone.now', return_value=self.limite.fecha):
            self.assertEqual(self.entregar().status_code, 400)
        self.limite.fecha = timezone.now() - timedelta(days=1)
        self.limite.save()
        self.assertEqual(self.entregar().status_code, 400)
        self.limite.delete()
        self.assertEqual(self.entregar().status_code, 400)
        self.assertFalse(self.articulo.versiones.exists())

    def test_validacion_del_archivo(self):
        for contenido, nombre in [(self.pdf, 'articulo.txt'), (b'Texto', 'falso.pdf'),
                                  (b'%PDF-1.7\narchivo truncado', 'truncado.pdf'),
                                  (self.pdf + bytes(10 * 1024 * 1024), 'grande.pdf')]:
            with self.subTest(nombre=nombre):
                self.assertEqual(self.entregar(contenido, nombre).status_code, 400)
        self.assertFalse(self.articulo.versiones.exists())

    def test_solo_en_la_etapa_de_correccion(self):
        for estado in ('postulado', 'en_revision', 'rechazado', 'aprobado_publicacion'):
            self.articulo.estado = estado
            self.articulo.save()
            self.assertEqual(self.entregar().status_code, 400)
        self.assertFalse(self.articulo.versiones.exists())
        self.articulo.estado = 'correccion_avalada'
        self.articulo.save()
        VersionArticulo.objects.create(articulo=self.articulo, tipo='final', archivo='final.pdf')
        self.assertEqual(self.entregar().status_code, 400)

    def test_fallo_de_registro_retira_el_pdf_y_conserva_el_estado(self):
        self.articulo.estado = 'correccion_no_avalada'
        self.articulo.save()
        storage = VersionArticulo._meta.get_field('archivo').storage
        with patch.object(storage, 'delete', wraps=storage.delete) as eliminar:
            with patch.object(VersionArticulo, 'save', side_effect=IntegrityError), self.assertRaises(IntegrityError):
                self.entregar()
        eliminar.assert_called_once()
        self.assertFalse(storage.exists(eliminar.call_args.args[0]))
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'correccion_no_avalada')
        self.assertFalse(self.articulo.versiones.exists())


class EntregarVersionFinalTests(APITestCase):
    def setUp(self):
        self.autor = Usuario.objects.create_user('autor@final.test', es_autor=True, es_comite=True)
        hoy = timezone.localdate()
        self.evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        self.limite = FechaLimite.objects.create(
            evento=self.evento, etapa=FechaLimite.Etapa.VERSION_FINAL, fecha=timezone.now() + timedelta(days=1),
        )
        self.articulo = Articulo.objects.create(evento=self.evento, autor_responsable=self.autor, titulo='Articulo',
                                               linea_tematica='sistemas_software', estado='correccion_avalada')
        self.corregida = self.articulo.versiones.create(tipo='corregida', archivo='corregida.pdf')
        for i in range(3):
            revisor = Usuario.objects.create_user(f'r{i}@final.test', es_comite=True)
            asignacion = AsignacionRevision.objects.create(articulo=self.articulo, revisor=revisor, estado='aceptada')
            if i < 2:
                AvalCorreccion.objects.create(asignacion=asignacion, version=self.corregida,
                                             decision='avala', comentarios='Conforme')
        self.url = f'/api/articulos/{self.articulo.pk}/version-final/'
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})
        self.pdfs = {}
        for campo in ('archivo', 'cesion_copyright'):
            pdf = BytesIO()
            escritor = PdfWriter()
            escritor.add_blank_page(width=300, height=400)
            escritor.add_metadata({'/Title': campo})
            escritor.write(pdf)
            self.pdfs[campo] = pdf.getvalue()

    def entregar(self, **cambios):
        datos = {campo: SimpleUploadedFile('documento.pdf', contenido)
                 for campo, contenido in {**self.pdfs, **cambios}.items() if contenido is not None}
        return self.client.post(self.url, datos, format='multipart')

    def test_registra_ambos_archivos_y_conserva_el_historial(self):
        respuesta = self.entregar()
        self.assertEqual(respuesta.status_code, 201, respuesta.data)
        self.assertEqual(respuesta.data['tipo'], 'final')
        version = self.articulo.versiones.get(pk=respuesta.data['id'])
        self.assertNotEqual(version.archivo.name, version.cesion_copyright.name)
        for campo, contenido in self.pdfs.items():
            with getattr(version, campo).open('rb') as pdf:
                self.assertEqual(pdf.read(), contenido)
        self.assertTrue(self.articulo.versiones.filter(pk=self.corregida.pk).exists())
        self.assertEqual(self.entregar().status_code, 400)
        self.assertEqual(self.articulo.versiones.filter(tipo='final').count(), 1)
        self.articulo.refresh_from_db()
        self.assertEqual(self.articulo.estado, 'correccion_avalada')

    def test_el_detalle_indica_si_ya_hay_version_final(self):
        detalle = f'/api/articulos/{self.articulo.pk}/'
        self.assertFalse(self.client.get(detalle).data['tiene_version_final'])

        self.entregar()

        self.assertTrue(self.client.get(detalle).data['tiene_version_final'])

    def test_ambos_pdf_son_obligatorios_validos_y_tienen_limite_individual(self):
        for campo in self.pdfs:
            for contenido in (None, b'%PDF-1.7\narchivo truncado', bytes(10 * 1024 * 1024 + 1)):
                with self.subTest(campo=campo, longitud=len(contenido or b'')):
                    respuesta = self.entregar(**{campo: contenido})
                    self.assertEqual(respuesta.status_code, 400)
                    self.assertIn(campo, respuesta.data)
        self.assertFalse(self.articulo.versiones.filter(tipo='final').exists())

    def test_exige_aval_en_la_corregida_vigente(self):
        self.articulo.estado = 'aceptado'
        self.articulo.save()
        self.assertEqual(self.entregar().status_code, 400)
        self.articulo.estado = 'correccion_avalada'
        self.articulo.save()
        self.articulo.versiones.create(tipo='corregida', archivo='nueva.pdf')
        self.assertEqual(self.entregar().status_code, 400)
        self.assertFalse(self.articulo.versiones.filter(tipo='final').exists())

    def test_solo_autor_responsable_con_rol_autor(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.entregar().status_code, 401)
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'comite'})
        self.assertEqual(self.entregar().status_code, 403)
        otro = Usuario.objects.create_user('ajeno@final.test', es_autor=True)
        self.client.force_authenticate(user=otro, token={'rol_activo': 'autor'})
        self.assertEqual(self.entregar().status_code, 404)
        self.assertFalse(self.articulo.versiones.filter(tipo='final').exists())

    def test_requiere_conferencia_activa_y_plazo_final_abierto(self):
        self.evento.activo = False
        self.evento.save()
        self.assertEqual(self.entregar().status_code, 400)
        self.evento.activo = True
        self.evento.save()
        for ahora in (self.limite.fecha, self.limite.fecha + timedelta(seconds=1)):
            with patch('apps.articulos.services.timezone.now', return_value=ahora):
                self.assertEqual(self.entregar().status_code, 400)
        self.limite.delete()
        self.assertEqual(self.entregar().status_code, 400)
        self.assertFalse(self.articulo.versiones.filter(tipo='final').exists())

    def test_segundo_archivo_falla_y_se_puede_reintentar(self):
        storage = VersionArticulo._meta.get_field('archivo').storage
        guardar = storage.save
        def guardar_solo_primero(nombre, contenido, **opciones):
            if guardados:
                raise OSError('Fallo al almacenar la cesion')
            guardados.append(guardar(nombre, contenido, **opciones))
            return guardados[0]

        guardados = []
        with patch.object(storage, 'save', side_effect=guardar_solo_primero), self.assertRaises(OSError):
            self.entregar()
        self.assertFalse(storage.exists(guardados[0]))
        self.assertFalse(self.articulo.versiones.filter(tipo='final').exists())
        self.assertEqual(self.entregar().status_code, 201)

    def test_fallo_del_registro_retira_ambos_archivos(self):
        storage = VersionArticulo._meta.get_field('archivo').storage
        with patch.object(storage, 'delete', wraps=storage.delete) as eliminar:
            with patch.object(VersionArticulo, 'save', side_effect=IntegrityError), self.assertRaises(IntegrityError):
                self.entregar()
        nombres = {llamada.args[0] for llamada in eliminar.call_args_list}
        self.assertEqual(len(nombres), 2)
        self.assertFalse(any(storage.exists(nombre) for nombre in nombres))
        self.assertFalse(self.articulo.versiones.filter(tipo='final').exists())
