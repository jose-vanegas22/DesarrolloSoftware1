import api from "./axios";

export const getSalas = (filtros) => api.get("/salas/", { params: filtros });
export const createSala = (datos) => api.post("/salas/", datos);
export const activarSala = (id) => api.post(`/salas/${id}/activar/`);
export const desactivarSala = (id) => api.post(`/salas/${id}/desactivar/`);