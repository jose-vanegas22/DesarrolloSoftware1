export const DURACION_PONENCIA = 45; // Igual que en el backend

const minutos = (hora) => {
  const [h, m] = hora.split(":").map(Number);
  return h * 60 + m;
};

const aHora = (total) => `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;

// Cuantas ponencias de 45 minutos caben en la sesion
export const totalCupos = (sesion) => (minutos(sesion.hora_fin) - minutos(sesion.hora_inicio)) / DURACION_PONENCIA;

export const cuposLibres = (sesion) => totalCupos(sesion) - sesion.ponencias.length;

// Espacios de 45 minutos de la sesion, cada uno con su ponencia o vacio
export const espaciosDeSesion = (sesion) =>
  Array.from({ length: totalCupos(sesion) }, (_, i) => {
    const hora = aHora(minutos(sesion.hora_inicio) + i * DURACION_PONENCIA);
    return { hora, ponencia: sesion.ponencias.find((ponencia) => ponencia.hora_inicio.slice(0, 5) === hora) };
  });