import api from "./axios";

export const getSesiones = (evento) => api.get("/sesiones/", { params: { evento } });
export const createSesion = (datos) => api.post("/sesiones/", datos);