from rest_framework.permissions import BasePermission
from apps.usuarios.permissions import es_gestor


class PermisoSesiones(BasePermission):
    def has_permission(self, request, view):
        return es_gestor(request)