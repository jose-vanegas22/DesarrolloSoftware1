from django.urls import path
from rest_framework.routers import SimpleRouter
from .views import (
    AgendaView, PonenciaViewSet, PropuestaAgendaGuardarView, PropuestaAgendaView, PublicacionAgendaView, SesionViewSet,
)

router = SimpleRouter()
router.register('sesiones', SesionViewSet, basename='sesion')
router.register('ponencias', PonenciaViewSet)

urlpatterns = [
    path('agenda/<int:evento_id>/', AgendaView.as_view(), name='agenda'),
    path('agenda/<int:evento_id>/publicacion/', PublicacionAgendaView.as_view(), name='publicacion-agenda'),
    path('agenda/<int:evento_id>/propuesta/', PropuestaAgendaView.as_view(), name='propuesta-agenda'),
    path('agenda/<int:evento_id>/propuesta/guardar/', PropuestaAgendaGuardarView.as_view(), name='propuesta-agenda-guardar'),
    *router.urls,
]