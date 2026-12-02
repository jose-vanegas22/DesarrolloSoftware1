import api from "./axios";

export const getResumenAutor = () => api.get("/articulos/resumen/");