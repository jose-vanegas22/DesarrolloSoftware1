from datetime import timedelta
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken
from apps.eventos.models import Evento
from apps.salas.models import Sala
from apps.usuarios.models import Usuario
from apps.articulos.models import Articulo, Autor
from .models import Ponencia, Sesion
from smtplib import SMTPException
from unittest.mock import patch
from django.core import mail


class SesionesTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(
            nombre='Conferencia', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34),
        )
        cls.dia = cls.evento.fecha_inicio
        cls.sala = Sala.objects.create(nombre='Sala 1', capacidad=40)
        cls.sala_2 = Sala.objects.create(nombre='Sala 2', capacidad=40)
        cls.sala_inactiva = Sala.objects.create(nombre='Sala cerrada', capacidad=40, activo=False)
        cls.comite = Usuario.objects.create_user(
            'comite@correo.com', 'clave12345', nombres='Carlos', apellidos='Comite', es_comite=True,
        )
        cls.autor = Usuario.objects.create_user(
            'autor@correo.com', 'clave12345', nombres='Ana', apellidos='Autora', es_autor=True,
        )

    def iniciar_sesion(self, usuario, rol):
        refresh = RefreshToken.for_user(usuario)
        refresh['rol_activo'] = rol
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def datos(self, **cambios):
        datos = {
            'evento': self.evento.id, 'sala': self.sala.id, 'linea_tematica': 'sistemas_software',
            'fecha': str(self.dia), 'hora_inicio': '09:00', 'hora_fin': '10:30',
        }
        datos.update(cambios)
        return datos

    def crear(self, **cambios):
        return self.client.post('/api/sesiones/', self.datos(**cambios), format='json')

    def sesion_existente(self, sala, inicio='09:00', fin='10:30', fecha=None, evento=None):
        return Sesion.objects.create(
            evento=evento or self.evento, sala=sala, linea_tematica='sistemas_software',
            fecha=fecha or self.dia, hora_inicio=inicio, hora_fin=fin,
        )

    # ---- Crear sesiones ----

    def test_comite_crea_una_sesion(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear()

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Sesion.objects.count(), 1)

    def test_no_permite_fecha_fuera_de_la_conferencia(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(fecha=str(self.evento.fecha_fin + timedelta(days=1)))

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('fecha', respuesta.data)

    def test_no_permite_hora_de_fin_antes_del_inicio(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_fin='08:00')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('hora_fin', respuesta.data)

    def test_no_permite_duracion_que_no_sea_multiplo_de_45(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_fin='10:00')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('hora_fin', respuesta.data)

    def test_no_permite_sala_inactiva(self):
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(sala=self.sala_inactiva.id)

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('sala', respuesta.data)

    def test_no_permite_cruce_en_la_misma_sala(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_inicio='10:00', hora_fin='10:45')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('sala', respuesta.data)

    def test_permite_sesiones_en_paralelo_en_salas_distintas(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(sala=self.sala_2.id)

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_permite_una_sesion_que_empieza_cuando_termina_otra(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.crear(hora_inicio='10:30', hora_fin='11:15')

        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_autor_no_puede_crear_sesiones(self):
        self.iniciar_sesion(self.autor, 'autor')

        respuesta = self.crear()

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)

    def test_lista_solo_las_sesiones_de_la_conferencia(self):
        otra = Evento.objects.create(nombre='Otra', fecha_inicio=self.dia, fecha_fin=self.dia)
        self.sesion_existente(self.sala)
        self.sesion_existente(self.sala_2, evento=otra)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.get(f'/api/sesiones/?evento={self.evento.id}')

        self.assertEqual(len(respuesta.data), 1)

    # ---- Desactivar salas (criterio que viene de HU-65) ----

    def test_no_desactiva_una_sala_con_sesiones_programadas(self):
        self.sesion_existente(self.sala)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post(f'/api/salas/{self.sala.id}/desactivar/')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.sala.refresh_from_db()
        self.assertTrue(self.sala.activo)

    def test_desactiva_una_sala_con_sesiones_pasadas(self):
        hoy = timezone.localdate()
        pasado = Evento.objects.create(
            nombre='Pasada', fecha_inicio=hoy - timedelta(days=10), fecha_fin=hoy - timedelta(days=8),
        )
        self.sesion_existente(self.sala, fecha=hoy - timedelta(days=9), evento=pasado)
        self.iniciar_sesion(self.comite, 'comite')

        respuesta = self.client.post(f'/api/salas/{self.sala.id}/desactivar/')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.sala.refresh_from_db()
        self.assertFalse(self.sala.activo)



# HU-23 (SCRUM-34): asignar ponencias a las sesiones
class PonenciasTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(
            nombre='Conferencia', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34),
        )
        dia = cls.evento.fecha_inicio
        sala_1 = Sala.objects.create(nombre='Sala 1', capacidad=40)
        sala_2 = Sala.objects.create(nombre='Sala 2', capacidad=40)
        # Dos sesiones a la misma hora en salas distintas; cada una tiene 2 espacios (9:00 y 9:45)
        cls.sesion = Sesion.objects.create(
            evento=cls.evento, sala=sala_1, linea_tematica='sistemas_software',
            fecha=dia, hora_inicio='09:00', hora_fin='10:30',
        )
        cls.sesion_paralela = Sesion.objects.create(
            evento=cls.evento, sala=sala_2, linea_tematica='sistemas_software',
            fecha=dia, hora_inicio='09:00', hora_fin='10:30',
        )
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.otro_autor = Usuario.objects.create_user('otro@correo.com', es_autor=True)

        cls.aceptado_1 = cls.crear(cls.autor)
        cls.aceptado_2 = cls.crear(cls.otro_autor)
        cls.aceptado_3 = cls.crear(cls.otro_autor)
        cls.otra_linea = cls.crear(cls.otro_autor, linea='sistemas_inteligentes')
        cls.postulado = cls.crear(cls.otro_autor, estado='postulado')
        cls.solo_aceptado = cls.crear(cls.otro_autor, estado='aceptado')  # Le falta la version final aprobada
        cls.deshabilitado = cls.crear(cls.otro_autor)
        Articulo.objects.filter(pk=cls.deshabilitado.pk).update(activo=False)

    @classmethod
    def crear(cls, autor, estado='aprobado_publicacion', linea='sistemas_software'):
        return Articulo.objects.create(
            evento=cls.evento, autor_responsable=autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica=linea, estado=estado,
        )

    def setUp(self):
        self.client.force_authenticate(user=self.comite, token={'rol_activo': 'comite'})

    def asignar(self, articulo, sesion=None):
        sesion = sesion or self.sesion
        return self.client.post(f'/api/sesiones/{sesion.id}/ponencias/', {'articulo': articulo.id}, format='json')

    def test_asigna_en_el_siguiente_espacio_libre(self):
        primera = self.asignar(self.aceptado_1)
        segunda = self.asignar(self.aceptado_2)

        self.assertEqual(primera.status_code, status.HTTP_201_CREATED)
        self.assertEqual((primera.data['hora_inicio'], primera.data['hora_fin']), ('09:00:00', '09:45:00'))
        self.assertEqual((segunda.data['hora_inicio'], segunda.data['hora_fin']), ('09:45:00', '10:30:00'))

    def test_no_asigna_si_la_sesion_esta_llena(self):
        self.asignar(self.aceptado_1)
        self.asignar(self.aceptado_2)

        respuesta = self.asignar(self.aceptado_3)

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('cupo', str(respuesta.data['articulo']))

    def test_rechaza_otra_linea_no_aceptados_y_deshabilitados(self):
        for articulo in [self.otra_linea, self.postulado, self.solo_aceptado, self.deshabilitado]:
            with self.subTest(articulo=articulo.pk):
                self.assertEqual(self.asignar(articulo).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Ponencia.objects.exists())

    def test_un_articulo_solo_aparece_una_vez_en_la_agenda(self):
        self.asignar(self.aceptado_1)

        respuesta = self.asignar(self.aceptado_1, self.sesion_paralela)

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_un_autor_no_presenta_dos_ponencias_a_la_misma_hora(self):
        self.asignar(self.aceptado_2)  # otro_autor queda a las 9:00 en la Sala 1

        respuesta = self.asignar(self.aceptado_3, self.sesion_paralela)  # Su otro articulo, en la Sala 2

        self.assertEqual(respuesta.data['hora_inicio'], '09:45:00')

    def test_lista_los_aceptados_sin_sesion(self):
        self.asignar(self.aceptado_1)

        respuesta = self.client.get(f'/api/sesiones/articulos-por-asignar/?evento={self.evento.id}')

        self.assertEqual({a['id'] for a in respuesta.data}, {self.aceptado_2.id, self.aceptado_3.id, self.otra_linea.id})

    def test_la_sesion_muestra_sus_ponencias(self):
        self.asignar(self.aceptado_1)

        respuesta = self.client.get(f'/api/sesiones/?evento={self.evento.id}')

        self.assertEqual(respuesta.data[0]['ponencias'][0]['articulo'], self.aceptado_1.id)

    def test_autor_no_puede_asignar_ponencias(self):
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})

        self.assertEqual(self.asignar(self.aceptado_1).status_code, status.HTTP_403_FORBIDDEN)

    # ---- Editar la agenda (HU-25) ----

    def editar(self, sesion, **datos):
        return self.client.patch(f'/api/sesiones/{sesion.id}/', datos, format='json')

    def mover(self, ponencia_id, sesion):
        return self.client.post(f'/api/ponencias/{ponencia_id}/mover/', {'sesion': sesion.id}, format='json')

    def test_edita_la_sala_y_el_horario_de_una_sesion(self):
        sala_3 = Sala.objects.create(nombre='Sala 3', capacidad=30)

        respuesta = self.editar(self.sesion, sala=sala_3.id, hora_inicio='14:00', hora_fin='15:30')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.sesion.refresh_from_db()
        self.assertEqual(self.sesion.sala, sala_3)

    def test_al_cambiar_el_horario_las_ponencias_se_corren(self):
        self.asignar(self.aceptado_1)
        self.asignar(self.aceptado_2)

        self.editar(self.sesion, hora_inicio='10:00', hora_fin='11:30')

        horas = self.sesion.ponencias.values_list('hora_inicio', flat=True)
        self.assertEqual([hora.strftime('%H:%M') for hora in horas], ['10:00', '10:45'])

    def test_no_achica_la_sesion_por_debajo_de_sus_ponencias(self):
        self.asignar(self.aceptado_1)
        self.asignar(self.aceptado_2)

        respuesta = self.editar(self.sesion, hora_fin='09:45')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_cambia_la_linea_de_una_sesion_con_ponencias(self):
        self.asignar(self.aceptado_1)

        respuesta = self.editar(self.sesion, linea_tematica='sistemas_inteligentes')

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_al_editar_no_choca_con_otra_sesion_de_la_misma_sala(self):
        respuesta = self.editar(self.sesion, sala=self.sesion_paralela.sala_id)

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_mueve_una_ponencia_a_otra_sesion_de_su_linea(self):
        ponencia = self.asignar(self.aceptado_1).data

        respuesta = self.mover(ponencia['id'], self.sesion_paralela)

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(Ponencia.objects.get(articulo=self.aceptado_1).sesion, self.sesion_paralela)

    def test_no_mueve_una_ponencia_a_otra_linea(self):
        otra_linea = Sesion.objects.create(
            evento=self.evento, sala=self.sesion.sala, linea_tematica='sistemas_inteligentes',
            fecha=self.sesion.fecha, hora_inicio='14:00', hora_fin='14:45',
        )
        ponencia = self.asignar(self.aceptado_1).data

        respuesta = self.mover(ponencia['id'], otra_linea)

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Ponencia.objects.get(articulo=self.aceptado_1).sesion, self.sesion)  # No se perdio

    def test_retirar_una_ponencia_devuelve_el_articulo_a_por_asignar(self):
        ponencia = self.asignar(self.aceptado_1).data

        respuesta = self.client.delete(f'/api/ponencias/{ponencia["id"]}/')

        self.assertEqual(respuesta.status_code, status.HTTP_204_NO_CONTENT)
        por_asignar = self.client.get(f'/api/sesiones/articulos-por-asignar/?evento={self.evento.id}')
        self.assertIn(self.aceptado_1.id, [articulo['id'] for articulo in por_asignar.data])

    def test_no_elimina_una_sesion_con_ponencias(self):
        self.asignar(self.aceptado_1)

        self.assertEqual(self.client.delete(f'/api/sesiones/{self.sesion.id}/').status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.delete(f'/api/sesiones/{self.sesion_paralela.id}/').status_code, status.HTTP_204_NO_CONTENT)

    def test_deshabilitar_un_articulo_lo_saca_de_la_agenda(self):
        self.asignar(self.aceptado_1)

        self.client.post(f'/api/articulos/{self.aceptado_1.id}/deshabilitar/')

        self.assertFalse(Ponencia.objects.filter(articulo=self.aceptado_1).exists())

    def test_autor_no_puede_editar_la_agenda(self):
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})

        self.assertEqual(self.editar(self.sesion, hora_fin='11:15').status_code, status.HTTP_403_FORBIDDEN)



# HU-26 (SCRUM-37): consultar la agenda
class ConsultarAgendaTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(
            nombre='Conferencia', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34),
        )
        cls.dia_1 = cls.evento.fecha_inicio
        cls.dia_2 = cls.dia_1 + timedelta(days=1)
        sala_1 = Sala.objects.create(nombre='Sala 1', capacidad=40)
        cls.sala_2 = Sala.objects.create(nombre='Sala 2', capacidad=40)
        cls.sesion_9 = cls.crear_sesion(sala_1, 'sistemas_software', cls.dia_1, '09:00', '10:30')
        cls.sesion_8 = cls.crear_sesion(cls.sala_2, 'sistemas_inteligentes', cls.dia_1, '08:00', '08:45')
        cls.sesion_dia_2 = cls.crear_sesion(sala_1, 'software_practica', cls.dia_2, '09:00', '09:45')

        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)

        cls.articulo = cls.crear_articulo('Articulo visible', ['Ana Autora', 'Carlos Coautor'])
        Ponencia.objects.create(sesion=cls.sesion_9, articulo=cls.articulo, hora_inicio='09:00', hora_fin='09:45')
        deshabilitado = cls.crear_articulo('Articulo deshabilitado', ['Bea Autora'])
        Ponencia.objects.create(sesion=cls.sesion_9, articulo=deshabilitado, hora_inicio='09:45', hora_fin='10:30')
        Articulo.objects.filter(pk=deshabilitado.pk).update(activo=False)

    @classmethod
    def crear_sesion(cls, sala, linea, fecha, inicio, fin):
        return Sesion.objects.create(
            evento=cls.evento, sala=sala, linea_tematica=linea, fecha=fecha, hora_inicio=inicio, hora_fin=fin,
        )

    @classmethod
    def crear_articulo(cls, titulo, autores):
        articulo = Articulo.objects.create(
            evento=cls.evento, autor_responsable=cls.autor, titulo=titulo, resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='aprobado_publicacion',
        )
        for indice, nombre in enumerate(autores):
            Autor.objects.create(articulo=articulo, nombre=nombre, afiliacion='Univalle', correo=f'a{indice}{articulo.pk}@correo.com')
        return articulo

    def consultar(self, usuario, rol, **filtros):
        self.client.force_authenticate(user=usuario, token={'rol_activo': rol})
        return self.client.get(f'/api/agenda/{self.evento.id}/', filtros)

    def publicar(self):
        Evento.objects.filter(pk=self.evento.pk).update(agenda_publicada=True)

    def test_comite_ve_la_agenda_ordenada_aunque_no_este_publicada(self):
        respuesta = self.consultar(self.comite, 'comite')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(
            [sesion['id'] for sesion in respuesta.data['sesiones']],
            [self.sesion_8.id, self.sesion_9.id, self.sesion_dia_2.id],
        )

    def test_autor_no_ve_la_agenda_sin_publicar(self):
        respuesta = self.consultar(self.autor, 'autor')

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)

    def test_autor_ve_la_agenda_publicada(self):
        self.publicar()

        respuesta = self.consultar(self.autor, 'autor')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

    def test_cada_ponencia_muestra_titulo_autores_y_horario_sin_deshabilitados(self):
        sesion = self.consultar(self.comite, 'comite').data['sesiones'][1]  # La de las 9:00

        self.assertEqual(len(sesion['ponencias']), 1)  # La del articulo deshabilitado no aparece
        ponencia = sesion['ponencias'][0]
        self.assertEqual(ponencia['titulo'], 'Articulo visible')
        self.assertEqual(ponencia['autores'], ['Ana Autora', 'Carlos Coautor'])
        self.assertEqual((ponencia['hora_inicio'], ponencia['hora_fin']), ('09:00:00', '09:45:00'))

    def test_filtra_por_fecha_sala_y_linea(self):
        casos = [
            ({'fecha': str(self.dia_2)}, [self.sesion_dia_2.id]),
            ({'sala': self.sala_2.id}, [self.sesion_8.id]),
            ({'linea_tematica': 'sistemas_software'}, [self.sesion_9.id]),
        ]
        for filtros, esperadas in casos:
            with self.subTest(filtros=filtros):
                respuesta = self.consultar(self.comite, 'comite', **filtros)
                self.assertEqual([sesion['id'] for sesion in respuesta.data['sesiones']], esperadas)

    def test_sin_sesion_responde_401(self):
        respuesta = self.client.get(f'/api/agenda/{self.evento.id}/')

        self.assertEqual(respuesta.status_code, status.HTTP_401_UNAUTHORIZED)



# HU-79 (SCRUM-549): publicar la agenda
class PublicarAgendaTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(nombre='Conferencia', fecha_inicio=hoy, fecha_fin=hoy)
        cls.sin_ponencias = Evento.objects.create(nombre='Conferencia vacia', fecha_inicio=hoy, fecha_fin=hoy)
        sala = Sala.objects.create(nombre='Sala 1', capacidad=40)
        sesion = Sesion.objects.create(
            evento=cls.evento, sala=sala, linea_tematica='sistemas_software',
            fecha=hoy, hora_inicio='09:00', hora_fin='10:30',
        )
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        cls.autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        programado = cls.crear_articulo()
        cls.crear_articulo()  # Aprobado que se queda sin sesion
        Ponencia.objects.create(sesion=sesion, articulo=programado, hora_inicio='09:00', hora_fin='09:45')

    @classmethod
    def crear_articulo(cls):
        return Articulo.objects.create(
            evento=cls.evento, autor_responsable=cls.autor, titulo='Articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='aprobado_publicacion',
        )

    def setUp(self):
        self.client.force_authenticate(user=self.comite, token={'rol_activo': 'comite'})

    def url(self, evento):
        return f'/api/agenda/{evento.id}/publicacion/'

    def test_publica_la_agenda_y_cuenta_los_aceptados_sin_sesion(self):
        respuesta = self.client.post(self.url(self.evento))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(respuesta.data['articulos_sin_sesion'], 1)
        self.evento.refresh_from_db()
        self.assertTrue(self.evento.agenda_publicada)

    def test_no_publica_una_agenda_sin_ponencias(self):
        respuesta = self.client.post(self.url(self.sin_ponencias))

        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)
        self.sin_ponencias.refresh_from_db()
        self.assertFalse(self.sin_ponencias.agenda_publicada)

    def test_despublica_la_agenda(self):
        self.client.post(self.url(self.evento))

        respuesta = self.client.delete(self.url(self.evento))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.evento.refresh_from_db()
        self.assertFalse(self.evento.agenda_publicada)

    def test_al_publicarla_el_autor_puede_consultarla(self):
        self.client.post(self.url(self.evento))
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})

        respuesta = self.client.get(f'/api/agenda/{self.evento.id}/')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

    def test_autor_no_puede_publicar(self):
        self.client.force_authenticate(user=self.autor, token={'rol_activo': 'autor'})

        respuesta = self.client.post(self.url(self.evento))

        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)


# HU-32 (SCRUM-69): correo a los autores cuando cambia una agenda publicada
class CorreoCambiosAgendaTests(APITestCase):

    @classmethod
    def setUpTestData(cls):
        hoy = timezone.localdate()
        cls.evento = Evento.objects.create(
            nombre='Conferencia', fecha_inicio=hoy + timedelta(days=30), fecha_fin=hoy + timedelta(days=34),
            agenda_publicada=True,
        )
        dia = cls.evento.fecha_inicio
        sala_1 = Sala.objects.create(nombre='Sala 1', capacidad=40)
        cls.sala_2 = Sala.objects.create(nombre='Sala 2', capacidad=40)
        cls.sesion = Sesion.objects.create(
            evento=cls.evento, sala=sala_1, linea_tematica='sistemas_software',
            fecha=dia, hora_inicio='09:00', hora_fin='10:30',
        )
        cls.otra_sesion = Sesion.objects.create(
            evento=cls.evento, sala=cls.sala_2, linea_tematica='sistemas_software',
            fecha=dia, hora_inicio='11:00', hora_fin='11:45',
        )
        cls.comite = Usuario.objects.create_user('comite@correo.com', es_comite=True)
        autor = Usuario.objects.create_user('autor@correo.com', es_autor=True)
        cls.articulo = Articulo.objects.create(
            evento=cls.evento, autor_responsable=autor, titulo='Mi articulo', resumen='Resumen',
            palabras_clave='prueba', linea_tematica='sistemas_software', estado='aprobado_publicacion',
        )
        Autor.objects.create(articulo=cls.articulo, nombre='Ana Autora', afiliacion='Univalle', correo='autor@correo.com')
        Autor.objects.create(articulo=cls.articulo, nombre='Carla Coautora', afiliacion='Univalle', correo='coautora@correo.com')
        cls.ponencia = Ponencia.objects.create(sesion=cls.sesion, articulo=cls.articulo, hora_inicio='09:00', hora_fin='09:45')

    def setUp(self):
        self.client.force_authenticate(user=self.comite, token={'rol_activo': 'comite'})

    def editar(self, **datos):
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.patch(f'/api/sesiones/{self.sesion.id}/', datos, format='json')

    def test_avisa_a_todos_los_autores_cuando_cambia_el_horario(self):
        self.editar(hora_inicio='14:00', hora_fin='15:30')

        self.assertEqual(len(mail.outbox), 1)
        correo = mail.outbox[0]
        self.assertEqual(set(correo.to), {'autor@correo.com', 'coautora@correo.com'})
        self.assertIn('Mi articulo', correo.body)
        self.assertIn('de 09:00 a 09:45, en Sala 1', correo.body)
        self.assertIn('de 14:00 a 14:45, en Sala 1', correo.body)

    def test_avisa_cuando_cambia_la_sala(self):
        self.editar(sala=self.sala_2.id)

        self.assertIn('de 09:00 a 09:45, en Sala 2', mail.outbox[0].body)

    def test_avisa_cuando_se_mueve_la_ponencia(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f'/api/ponencias/{self.ponencia.id}/mover/', {'sesion': self.otra_sesion.id}, format='json')

        self.assertIn('de 11:00 a 11:45, en Sala 2', mail.outbox[0].body)

    def test_avisa_cuando_se_retira_de_la_agenda(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.client.delete(f'/api/ponencias/{self.ponencia.id}/')

        self.assertIn('se retiró de la agenda', mail.outbox[0].body)

    def test_no_avisa_si_la_agenda_no_esta_publicada(self):
        Evento.objects.filter(pk=self.evento.pk).update(agenda_publicada=False)

        self.editar(hora_inicio='14:00', hora_fin='15:30')

        self.assertEqual(len(mail.outbox), 0)

    def test_el_cambio_se_guarda_si_falla_el_correo(self):
        with patch('apps.agenda.services.send_mail', side_effect=SMTPException):
            respuesta = self.editar(hora_inicio='14:00', hora_fin='15:30')

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.ponencia.refresh_from_db()
        self.assertEqual(self.ponencia.hora_inicio.strftime('%H:%M'), '14:00')