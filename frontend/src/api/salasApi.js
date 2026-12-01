import api from "./axios";

export const getSalas = () => api.get("/salas/");
export const createSala = (datos) => api.post("/salas/", datos);
export const activarSala = (id) => api.post(`/salas/${id}/activar/`);
export const desactivarSala = (id) => api.post(`/salas/${id}/desactivar/`);