from rest_framework.permissions import BasePermission
from apps.usuarios.permissions import es_gestor, obtener_rol_activo

# Los permisos dependen de la accion y del rol activo de la sesion.
class PermisoArticulos(BasePermission):
    def has_permission(self, request, view): # DERF ejecuta esta funcion automaticamente antes de atender cada peticion, request es la peticion con el usuario y el token
        rol = obtener_rol_activo(request) # Lee el rol y lo guarda
        if view.action == 'avalar_correccion':
            return rol == 'comite'
        if view.action == 'avales_correccion':
            return rol is not None
        if view.action in ('deshabilitar', 'graficos'): # Los graficos del dashboard (HU-73) son solo para administrador y comite
            return es_gestor(request)
        if view.action in ('list', 'retrieve', 'evaluaciones', 'descargar', 'versiones', 'historial'): # Consultar la lista, el detalle, las evaluaciones o descargar el PDF se permite a cualquier rol valido
            return rol is not None
        if view.action in ('revisores', 'evaluar', 'decision_final', 'responder_asignacion', 'mis_revisiones'): # Asignar/consultar revisores, evaluar y decidir la version final (HU-63) queda solo para el comite
            return rol == 'comite'
        return rol == 'autor'
