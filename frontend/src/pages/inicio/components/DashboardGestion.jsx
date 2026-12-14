import { useEffect, useState } from "react";
import { getEventos } from "../../../api/eventosApi";
import GraficosConferencia from "./GraficosConferencia";
import "./DashboardAutor.css";
import "./DashboardGestion.css";

// Dashboard de administracion y comite: se elige una conferencia y se ven sus datos.
// HU-73 aporta los graficos; los indicadores de la HU-27 van en este mismo componente.
export default function DashboardGestion() {
  const [conferencias, setConferencias] = useState(null);
  const [eventoId, setEventoId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    getEventos()
      .then(({ data }) => {
        setConferencias(data);
        if (data.length > 0) setEventoId(String(data[0].id)); // La mas reciente primero
      })
      .catch(() => setError("No se pudieron cargar las conferencias."));
  }, []);

  if (error) return <p className="mensaje-error">{error}</p>;
  if (!conferencias) return <p>Cargando conferencias...</p>;

  return (
    <section className="dashboard-gestion">
      <header className="dashboard-gestion-encabezado">
        <div>
          <h1>Dashboard de la conferencia</h1>
          <p className="dashboard-texto">Revisa cómo avanzan las postulaciones y las revisiones.</p>
        </div>
        {conferencias.length > 0 && (
          <div className="campo dashboard-gestion-selector">
            <label htmlFor="dashboard-conferencia">Conferencia</label>
            <select id="dashboard-conferencia" value={eventoId} onChange={(e) => setEventoId(e.target.value)}>
              {conferencias.map((conferencia) => (
                <option key={conferencia.id} value={conferencia.id}>{conferencia.nombre}</option>
              ))}
            </select>
          </div>
        )}
      </header>

      {conferencias.length === 0 ? (
        <p className="dashboard-texto">Todavía no hay conferencias creadas.</p>
      ) : (
        <GraficosConferencia eventoId={eventoId} />
      )}
    </section>
  );
}
