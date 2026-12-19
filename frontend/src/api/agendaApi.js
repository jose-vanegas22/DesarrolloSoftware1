import api from "./axios";

export const getSesiones = (evento) => api.get("/sesiones/", { params: { evento } });
export const createSesion = (datos) => api.post("/sesiones/", datos);
export const getArticulosPorAsignar = (evento) => api.get("/sesiones/articulos-por-asignar/", { params: { evento } });
export const asignarPonencia = (sesionId, articulo) => api.post(`/sesiones/${sesionId}/ponencias/`, { articulo });
export const updateSesion = (id, datos) => api.patch(`/sesiones/${id}/`, datos);
export const deleteSesion = (id) => api.delete(`/sesiones/${id}/`);
export const moverPonencia = (id, sesion) => api.post(`/ponencias/${id}/mover/`, { sesion });
export const retirarPonencia = (id) => api.delete(`/ponencias/${id}/`);
export const getAgenda = (eventoId, filtros) => api.get(`/agenda/${eventoId}/`, { params: filtros });
export const publicarAgenda = (eventoId) => api.post(`/agenda/${eventoId}/publicacion/`);
export const despublicarAgenda = (eventoId) => api.delete(`/agenda/${eventoId}/publicacion/`);
export const generarPropuestaAgenda = (eventoId) => api.post(`/agenda/${eventoId}/propuesta/`);
export const guardarPropuestaAgenda = (eventoId, asignaciones) =>
  api.post(`/agenda/${eventoId}/propuesta/guardar/`, {
    asignaciones: asignaciones.map(({ articulo, sesion }) => ({ articulo, sesion })),
  });