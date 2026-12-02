import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { getSesiones } from "../../api/agendaApi";
import { getEvento } from "../../api/eventosApi";
import SesionModal from "./components/SesionModal";
import "../conferencias/ConferenciasPage.css";

const formatearFecha = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "long", day: "2-digit", month: "short" });

export default function SesionesPage() {
  const { id } = useParams();
  const [conferencia, setConferencia] = useState(null);
  const [sesiones, setSesiones] = useState([]);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [creando, setCreando] = useState(false);
  const [version, setVersion] = useState(0); // Al cambiar, se vuelve a cargar la lista

  useEffect(() => {
    Promise.all([getEvento(id), getSesiones(id)])
      .then(([respuestaConferencia, respuestaSesiones]) => {
        setConferencia(respuestaConferencia.data);
        setSesiones(respuestaSesiones.data);
      })
      .catch(() => setError("No se pudieron cargar las sesiones."));
  }, [id, version]);

  const handleGuardado = () => {
    setCreando(false);
    setMensaje("Sesión creada correctamente.");
    setVersion(version + 1);
  };

  return (
    <section className="conferencias-pagina">
      <div className="conferencias-encabezado">
        <div>
          <h1>Sesiones de la agenda</h1>
          {conferencia && <p>{conferencia.nombre}</p>}
        </div>
        {conferencia && (
          <button className="boton boton-principal" type="button" onClick={() => setCreando(true)}>
            <Plus size={16} aria-hidden="true" />
            Crear sesión
          </button>
        )}
      </div>

      {mensaje && <p className="mensaje-exito">{mensaje}</p>}
      {error && <p className="mensaje-error">{error}</p>}
      {!conferencia && !error && <p>Cargando sesiones...</p>}
      {conferencia && sesiones.length === 0 && <p>Esta conferencia todavía no tiene sesiones.</p>}
      {sesiones.length > 0 && (
        <div className="conferencias-tabla">
          <table>
            <thead>
              <tr>
                <th>Fecha</th>
                <th>Horario</th>
                <th>Sala</th>
                <th>Línea temática</th>
              </tr>
            </thead>
            <tbody>
              {sesiones.map((sesion) => (
                <tr key={sesion.id}>
                  <td className="conferencias-nombre">{formatearFecha(sesion.fecha)}</td>
                  <td className="conferencias-fecha">{sesion.hora_inicio.slice(0, 5)} a {sesion.hora_fin.slice(0, 5)}</td>
                  <td className="conferencias-fecha">{sesion.sala_nombre}</td>
                  <td className="conferencias-fecha">{sesion.linea_tematica_nombre}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {creando && <SesionModal conferencia={conferencia} onCerrar={() => setCreando(false)} onGuardado={handleGuardado} />}
    </section>
  );
}