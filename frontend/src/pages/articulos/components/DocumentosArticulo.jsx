import { FileText } from "lucide-react";
import { useEffect, useState } from "react";
import { descargarPdf, getVersiones } from "../../../api/articulosApi";

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleDateString("es-CO", { day: "numeric", month: "short", year: "numeric" });

// HU-22: historial de versiones del articulo con la vigente marcada.
// Cada boton pide un enlace nuevo, porque los enlaces vencen a los 5 minutos.
// children permite agregar debajo el formulario para reemplazar el PDF.
export default function DocumentosArticulo({ articuloId, children }) {
  const [versiones, setVersiones] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    getVersiones(articuloId)
      .then(({ data }) => setVersiones(data))
      .catch(() => setError("No se pudieron cargar los documentos."))
      .finally(() => setCargando(false));
  }, [articuloId]);

  const abrir = async (versionId, documento) => {
    setError("");
    try {
      const { data } = await descargarPdf(articuloId, versionId, documento);
      window.open(data.url, "_blank", "noopener");
    } catch (err) {
      setError(err.response?.data?.detail || "No se pudo abrir el PDF.");
    }
  };

  // La version final trae ademas la cesion de derechos, que se muestra como un documento aparte
  const documentos = versiones.flatMap((version) => [
    {
      clave: `version-${version.id}`,
      nombre: `Versión ${version.tipo_nombre.toLowerCase()}`,
      fecha: version.creado,
      vigente: version.vigente,
      abrir: () => abrir(version.id),
    },
    ...(version.tiene_cesion
      ? [{ clave: `cesion-${version.id}`, nombre: "Cesión de derechos", fecha: version.creado, vigente: false, abrir: () => abrir(version.id, "cesion") }]
      : []),
  ]);

  return (
    <section className="detalle-tarjeta">
      <h2>Documentos</h2>

      {cargando && <p className="detalle-texto">Cargando documentos...</p>}
      {!cargando && !error && documentos.length === 0 && (
        <p className="detalle-texto">Todavía no se ha entregado el PDF.</p>
      )}

      {documentos.length > 0 && (
        <ul className="detalle-documentos">
          {documentos.map((documento) => (
            <li key={documento.clave}>
              <FileText size={20} aria-hidden="true" className="detalle-documento-icono" />
              <span className="detalle-documento-nombre">
                <strong>{documento.nombre}</strong>
                <span>{formatearFecha(documento.fecha)}</span>
              </span>
              {documento.vigente && <span className="detalle-vigente">Vigente</span>}
              <button
                className="boton boton-secundario"
                type="button"
                aria-label={`Abrir ${documento.nombre}`}
                onClick={documento.abrir}
              >
                Abrir
              </button>
            </li>
          ))}
        </ul>
      )}

      {error && <p className="mensaje-error">{error}</p>}
      {children}
    </section>
  );
}
