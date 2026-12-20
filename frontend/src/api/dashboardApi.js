import api from "./axios";

export const getResumenAutor = () => api.get("/articulos/resumen/");

// HU-73: datos de los graficos de una conferencia (solo administrador y comite)
export const getGraficosConferencia = (evento) => api.get("/articulos/graficos/", { params: { evento } });
