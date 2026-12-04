import api from "./axios";

export const getSesiones = (evento) => api.get("/sesiones/", { params: { evento } });
export const createSesion = (datos) => api.post("/sesiones/", datos);
export const getArticulosPorAsignar = (evento) => api.get("/sesiones/articulos-por-asignar/", { params: { evento } });
export const asignarPonencia = (sesionId, articulo) => api.post(`/sesiones/${sesionId}/ponencias/`, { articulo });