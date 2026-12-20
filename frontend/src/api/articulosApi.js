import api from "./axios";

export const getArticulos = (filtros) => api.get("/articulos/", { params: filtros }); // Para traer o listar
export const getArticulo = (id) => api.get(`/articulos/${id}/`);
export const deshabilitarArticulo = (id) => api.post(`/articulos/${id}/deshabilitar/`); // Solo administrador o comite. No se puede deshacer
export const evaluarArticulo = (id, datos) => api.post(`/articulos/${id}/evaluacion/`, datos);
export const getEvaluaciones = (id) => api.get(`/articulos/${id}/evaluaciones/`); // El autor consulta las evaluaciones de su articulo
export const quitarCoautor = (id, autorId) => api.delete(`/articulos/${id}/autores/${autorId}/`);
export const createArticulo = (datos) => api.post("/articulos/", datos); // Llama al endpoint para crear un articulo
export const updateArticulo = (id, datos) => api.patch(`/articulos/${id}/`, datos); // PATCH: solo envia los campos que cambian
export const descargarPdf = (id, version, documento) => api.get(`/articulos/${id}/descargar/`, { params: { version, documento } }); // Enlace temporal de 5 minutos. documento="cesion" trae la cesion de derechos
export const getVersiones = (id) => api.get(`/articulos/${id}/versiones/`); // HU-22: historial de versiones
export const getHistorialEvaluaciones = (id) => api.get(`/articulos/${id}/historial/`); // HU-64: evaluaciones, avales y decision final


export const subirPdf = (id, archivo) => {
  const datos = new FormData();
  datos.append("archivo", archivo);
  return api.post(`/articulos/${id}/pdf/`, datos);
};

export const reemplazarPdfArticulo = (id, formData) => {
  return api.patch(`/articulos/${id}/reemplazar-pdf/`, formData, {
    headers: {
      "Content-Type": "multipart/form-data",
    },
  });
};

export const getRevisores = (id) => api.get(`/articulos/${id}/revisores/`);


export const getMisRevisiones = () => api.get("/articulos/mis-revisiones/"); // HU-66: asignaciones del revisor
export const responderAsignacion = (id, datos) => api.post(`/articulos/${id}/asignacion/`, datos); // HU-74: aceptar o rechazar
export const asignarRevisores = (id, revisores) => api.post(`/articulos/${id}/revisores/`, { revisores });

export const registrarAvalCorreccion = (id, datos) => api.post(`/articulos/${id}/aval-correccion/`, datos); // HU-62: el revisor avala o no la version corregida
export const getAvalesCorreccion = (id) => api.get(`/articulos/${id}/avales-correccion/`);
export const decidirVersionFinal = (id, datos) => api.post(`/articulos/${id}/decision-final/`, datos); // HU-63: el comite aprueba o rechaza la version final

// HU-20: el autor entrega la version corregida de un articulo aceptado
export const entregarVersionCorregida = (id, archivo) => {
  const datos = new FormData();
  datos.append("archivo", archivo);
  return api.post(`/articulos/${id}/version-corregida/`, datos);
};

// HU-21: el autor entrega la version final junto con la cesion de derechos
export const entregarVersionFinal = (id, archivo, cesion) => {
  const datos = new FormData();
  datos.append("archivo", archivo);
  datos.append("cesion_copyright", cesion);
  return api.post(`/articulos/${id}/version-final/`, datos);
};
