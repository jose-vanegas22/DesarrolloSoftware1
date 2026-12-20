import { Check } from "lucide-react";

const PASOS = [
  "Postulado",
  "En revisión",
  "Aceptado",
  "Corrección entregada",
  "Corrección avalada",
  "Versión final",
  "Aprobado para publicación",
];

// Paso en el que va el articulo. "error" reemplaza el nombre del paso cuando el proceso se detuvo ahi.
const pasoActual = (articulo) => {
  switch (articulo.estado) {
    case "postulado":
      return { actual: 0 };
    case "en_revision":
      return { actual: 1 };
    case "rechazado":
      return { actual: 2, error: "Rechazado" };
    case "aceptado":
      return { actual: articulo.version_corregida_vigente ? 4 : 3 };
    case "correccion_no_avalada":
      return { actual: 4, error: "Corrección no avalada" };
    case "correccion_avalada":
      return { actual: articulo.tiene_version_final ? 6 : 5 };
    case "aprobado_publicacion":
      return { actual: PASOS.length };
    default:
      return { actual: 0 };
  }
};

// Muestra de un vistazo en que etapa del proceso va el articulo
export default function LineaTiempoArticulo({ articulo }) {
  const { actual, error } = pasoActual(articulo);

  return (
    <section className="detalle-tarjeta" aria-label="Progreso del artículo">
      <ol className="linea-tiempo">
        {PASOS.map((nombre, indice) => {
          const estado =
            indice < actual ? "hecho" : indice === actual ? (error ? "error" : "actual") : "pendiente";
          return (
            <li
              key={nombre}
              className={`linea-paso linea-paso-${estado}`}
              aria-current={indice === actual ? "step" : undefined}
            >
              <span className="linea-marca">
                {estado === "hecho" ? <Check size={14} aria-hidden="true" /> : indice + 1}
              </span>
              <span className="linea-nombre">{indice === actual && error ? error : nombre}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
