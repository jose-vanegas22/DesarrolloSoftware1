from rest_framework.routers import SimpleRouter
from .views import SesionViewSet

router = SimpleRouter()
router.register('sesiones', SesionViewSet, basename='sesion')

urlpatterns = router.urls