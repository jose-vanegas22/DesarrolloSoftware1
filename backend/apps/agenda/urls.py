from rest_framework.routers import SimpleRouter
from .views import PonenciaViewSet, SesionViewSet

router = SimpleRouter()
router.register('sesiones', SesionViewSet, basename='sesion')
router.register('ponencias', PonenciaViewSet)

urlpatterns = router.urls