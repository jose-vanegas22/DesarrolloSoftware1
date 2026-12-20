import { useEffect, useState } from "react";
import { getAvalesCorreccion } from "../../../api/articulosApi";

const ETIQUETA_ESTADO = {
  aceptado: "Aceptado (pendiente aval de corrección)",
  correccion_avalada: "Corrección avalada",
  correccion_no_avalada: "Corrección no avalada",
};

// Para volver a cargarla, la pagina le cambia el key: asi el componente se crea de nuevo con sus estados iniciales
export default function ListaAvalesCorreccion({ articuloId, estadoArticulo, esComite }) {
  const [avales, setAvales] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [pendienteVotoPropio, setPendienteVotoPropio] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let activo = true;

    getAvalesCorreccion(articuloId)
      .then(({ data }) => {
        if (!activo) return;
        setAvales(Array.isArray(data) ? data : []);
      })
      .catch((err) => {
        if (!activo) return;
        if (esComite && err.response?.status === 403) {
          setPendienteVotoPropio(true);
          setAvales([]);
        } else {
          setError(
            err.response?.data?.detail ||
              "No se pudieron consultar los avales de la versión corregida."
          );
        }
      })
      .finally(() => {
        if (activo) setCargando(false);
      });

    return () => {
      activo = false;
    };
  }, [articuloId, esComite]);

  return (
    <section className="detalle-tarjeta">
      <h2>Avales de la versión corregida</h2>
      <p className="detalle-texto">
        <strong>Estado actual:</strong> {ETIQUETA_ESTADO[estadoArticulo] || estadoArticulo}
      </p>

      {cargando && <p className="detalle-texto">Cargando avales...</p>}

      {!cargando && pendienteVotoPropio && (
        <p className="detalle-texto">
          Podrás ver los avales de los demás revisores una vez registres tu propio aval.
        </p>
      )}

      {!cargando && error && <p className="mensaje-error">{error}</p>}

      {!cargando && !pendienteVotoPropio && !error && avales.length === 0 && (
        <p className="detalle-texto">
          Aún no hay avales registrados para la versión corregida vigente.
        </p>
      )}

      {!cargando && !pendienteVotoPropio && !error && avales.length > 0 && (
        <ul className="detalle-texto">
          {avales.map((aval, indice) => (
            <li key={aval.id ?? indice}>
              <p>
                <strong>Evaluación anónima #{indice + 1}:</strong>{" "}
                {aval.decision === "avala" ? "Avala" : "No avala"}
              </p>
              <p>{aval.comentarios}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}