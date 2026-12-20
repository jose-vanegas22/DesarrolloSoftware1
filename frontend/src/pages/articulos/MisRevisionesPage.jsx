import { useEffect, useState } from "react";
import { Link } from "react-router";
import { getMisRevisiones } from "../../api/articulosApi";
import "./ArticuloDetallePage.css";
import "../inicio/components/DashboardAutor.css";

// Los tres grupos que pide la HU, con el texto del boton que lleva al articulo
const GRUPOS = [
  { estado: "pendiente", titulo: "Pendientes de aceptar", accion: "Responder", vacio: "No tienes asignaciones por responder." },
  { estado: "aceptada", titulo: "Aceptadas por evaluar", accion: "Evaluar", vacio: "No tienes evaluaciones pendientes." },
  { estado: "evaluada", titulo: "Evaluadas", accion: "Ver artículo", vacio: "Todavía no has evaluado artículos." },
];

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleString("es-CO", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" });

// HU-66: el revisor consulta los articulos que tiene asignados y su estado
export default function MisRevisionesPage() {
  const [revisiones, setRevisiones] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    getMisRevisiones()
      .then(({ data }) => setRevisiones(data))
      .catch(() => setError("No se pudieron cargar tus revisiones."));
  }, []);

  return (
    <section className="detalle-pagina">
      <div className="detalle-encabezado">
        <div>
          <h1>Mis revisiones</h1>
          <p className="dashboard-texto">Artículos que te asignaron para revisar y lo que falta en cada uno.</p>
        </div>
      </div>

      {error && <p className="mensaje-error">{error}</p>}
      {!revisiones && !error && <p>Cargando revisiones...</p>}

      {revisiones &&
        GRUPOS.map((grupo) => {
          const filas = revisiones.filter((revision) => revision.estado === grupo.estado);
          return (
            <div key={grupo.estado} className="detalle-tarjeta">
              <h2>{grupo.titulo} ({filas.length})</h2>
              {filas.length === 0 ? (
                <p className="dashboard-texto">{grupo.vacio}</p>
              ) : (
                <ul className="dashboard-lista">
                  {filas.map((revision) => (
                    <li key={revision.asignacion}>
                      <div>
                        <strong>{revision.titulo}</strong>
                        <span className="dashboard-texto">
                          {revision.conferencia} · {revision.linea_tematica_nombre} · Artículo {revision.estado_articulo_nombre.toLowerCase()}
                        </span>
                      </div>
                      <span className="dashboard-fecha">
                        {revision.fecha_limite ? `Revisión hasta el ${formatearFecha(revision.fecha_limite)}` : "Sin fecha límite"}
                      </span>
                      <Link className="boton boton-secundario" to={`/articulos/${revision.articulo}`}>
                        {grupo.accion}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
    </section>
  );
}
