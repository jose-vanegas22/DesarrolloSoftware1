import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { getArticulosPorAsignar, getSesiones } from "../../api/agendaApi";
import { getEvento } from "../../api/eventosApi";
import SesionModal from "./components/SesionModal";
import "../conferencias/ConferenciasPage.css";
import ArticulosPorAsignar from "./components/ArticulosPorAsignar";
import "./AgendaPage.css";
import PonenciasModal from "./components/PonenciasModal";
import { totalCupos } from "./agendaUtils";


const formatearFecha = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "long", day: "2-digit", month: "short" });

export default function SesionesPage() {
  const { id } = useParams();
  const [conferencia, setConferencia] = useState(null);
  const [sesiones, setSesiones] = useState([]);
  const [articulos, setArticulos] = useState([]);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [creando, setCreando] = useState(false);
  const [version, setVersion] = useState(0); // Al cambiar, se vuelve a cargar la lista
  const [sesionAbiertaId, setSesionAbiertaId] = useState(null);
  const [sesionEditadaId, setSesionEditadaId] = useState(null);
  const sesionEditada = sesiones.find((sesion) => sesion.id === sesionEditadaId);


  useEffect(() => {
    Promise.all([getEvento(id), getSesiones(id), getArticulosPorAsignar(id)])
      .then(([respuestaConferencia, respuestaSesiones, respuestaArticulos]) => {
        setConferencia(respuestaConferencia.data);
        setSesiones(respuestaSesiones.data);
        setArticulos(respuestaArticulos.data);
      })
      .catch(() => setError("No se pudieron cargar las sesiones."));
  }, [id, version]);

  const handleGuardado = () => {
    setMensaje(sesionEditada ? "Sesión actualizada correctamente." : "Sesión creada correctamente.");
    setCreando(false);
    setSesionEditadaId(null);
    setVersion(version + 1);
  };

  // Mover, retirar o eliminar: se muestra el mensaje y se recarga la agenda
  const handleCambioAgenda = (texto) => {
    setMensaje(texto);
    setVersion(version + 1);
  };

  // Al asignar se recargan las sesiones y la lista, asi el articulo pasa de la lista a su sesion
  const handleAsignado = (titulo) => {
    setMensaje(`"${titulo}" quedó asignado a la agenda.`);
    setVersion(version + 1);
  };

  const sesionAbierta = sesiones.find((sesion) => sesion.id === sesionAbiertaId);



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
        <>
          <p className="agenda-ayuda">Desliza a los lados para ver más sesiones. Toca una sesión para ver sus ponencias.</p>
          <div className="agenda-calendario">
            {sesiones.map((sesion) => {
              const fecha = new Date(`${sesion.fecha}T00:00:00`);
              const total = totalCupos(sesion);
              const llena = sesion.ponencias.length === total;
              return (
                <button
                  key={sesion.id}
                  type="button"
                  className="agenda-hoja"
                  onClick={() => setSesionAbiertaId(sesion.id)}
                  aria-label={`Ver ponencias de la sesión del ${formatearFecha(sesion.fecha)} a las ${sesion.hora_inicio.slice(0, 5)}`}
                >
                  <span className="agenda-hoja-fecha">
                    <span>{fecha.toLocaleDateString("es-CO", { weekday: "long" })}</span>
                    <strong>{fecha.getDate()}</strong>
                    <span>{fecha.toLocaleDateString("es-CO", { month: "long" })}</span>
                  </span>
                  <span className="agenda-hoja-datos">
                    <strong>{sesion.hora_inicio.slice(0, 5)} a {sesion.hora_fin.slice(0, 5)}</strong>
                    <span className="agenda-hoja-sala">{sesion.sala_nombre}</span>
                    <span className="agenda-hoja-linea">{sesion.linea_tematica_nombre}</span>
                    <span className={llena ? "agenda-hoja-cupo agenda-hoja-llena" : "agenda-hoja-cupo"}>
                      {llena ? `Sesión llena · ${total} de ${total}` : `${sesion.ponencias.length} de ${total} ponencias`}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
        </>
      )}

      {conferencia && <ArticulosPorAsignar articulos={articulos} sesiones={sesiones} onAsignado={handleAsignado} />}

      {(creando || sesionEditada) && (
        <SesionModal
          conferencia={conferencia}
          sesion={sesionEditada}
          onCerrar={() => { setCreando(false); setSesionEditadaId(null); }}
          onGuardado={handleGuardado}
        />
      )}

      {/* Mientras se edita la sesion, su modal se oculta; al guardar vuelve a aparecer con los datos nuevos */}
      {sesionAbierta && !sesionEditada && (
        <PonenciasModal
          sesion={sesionAbierta}
          sesiones={sesiones}
          onCerrar={() => setSesionAbiertaId(null)}
          onEditar={() => setSesionEditadaId(sesionAbierta.id)}
          onCambio={handleCambioAgenda}
        />
      )}

    </section>
  );
}