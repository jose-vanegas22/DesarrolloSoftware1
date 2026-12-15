import api from "./axios";

export const getArticulos = (filtros) => api.get("/articulos/", { params: filtros });
export const getArticulo = (id) => api.get(`/articulos/${id}/`);
export const createArticulo = (datos) => api.post("/articulos/", datos);
export const updateArticulo = (id, datos) => api.patch(`/articulos/${id}/`, datos);
export const deshabilitarArticulo = (id) => api.post(`/articulos/${id}/deshabilitar/`);

export const evaluarArticulo = (id, datos) => api.post(`/articulos/${id}/evaluacion/`, datos);
export const getEvaluaciones = (id) => api.get(`/articulos/${id}/evaluaciones/`);

export const asignarRevisores = (id, datos) => api.post(`/articulos/${id}/revisores/`, datos);
export const getRevisores = (id) => api.get(`/articulos/${id}/revisores/`);

export const quitarCoautor = (id, autorId) => api.delete(`/articulos/${id}/autores/${autorId}/`);

export const descargarPdf = (id, version) =>
  api.get(`/articulos/${id}/pdf/`, { params: version ? { version } : {} });

export const subirPdf = (id, archivo) => {
  const datos = new FormData();
  datos.append("archivo", archivo);
  return api.post(`/articulos/${id}/pdf/`, datos);
};

export const reemplazarPdfArticulo = (id, formData) => {
  return api.patch(`/articulos/${id}/reemplazar-pdf/`, formData);
};

export const registrarAvalCorreccion = (id, datos) =>
  api.post(`/articulos/${id}/aval-correccion/`, datos);

export const getAvalesCorreccion = (id) =>
  api.get(`/articulos/${id}/avales-correccion/`);