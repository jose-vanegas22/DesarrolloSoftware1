import { useEffect, useState } from "react";
import { getHistorialEvaluaciones } from "../../../api/articulosApi";

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleString("es-CO", {
    day: "2-digit", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit",
  });

// HU-64: evaluaciones, avales y decisiones sobre la version final, por fecha.
// El nombre del revisor solo llega para administrador y comite.
export default function HistorialEvaluaciones({ articuloId }) {
  const [registros, setRegistros] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getHistorialEvaluaciones(articuloId)
      .then(({ data }) => setRegistros(data))
      .catch(() => setError("No se pudo cargar el historial de evaluaciones."));
  }, [articuloId]);

  return (
    <div className="detalle-tarjeta">
      <h2>Historial de evaluaciones</h2>
      {error && <p className="mensaje-error">{error}</p>}
      {!registros && !error && <p className="detalle-texto">Cargando historial...</p>}
      {registros?.length === 0 && <p className="detalle-texto">El artículo todavía no tiene evaluaciones.</p>}

      {registros?.length > 0 && (
        <ul className="detalle-autores">
          {registros.map((registro, indice) => (
            <li key={indice}>
              <div>
                <strong>{registro.tipo_nombre}</strong>
                <span className="detalle-etiqueta">{registro.decision_nombre}</span>
                <p>
                  {formatearFecha(registro.creado)}
                  {registro.revisor && ` · ${registro.revisor}`}
                </p>
                {registro.comentario && <p className="detalle-texto">{registro.comentario}</p>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
