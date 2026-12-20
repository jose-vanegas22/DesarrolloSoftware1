import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { despublicarAgenda, getAgenda, getArticulosPorAsignar, publicarAgenda } from "../../api/agendaApi";
import { obtenerRolActivo } from "../../api/authApi";
import { getSalas } from "../../api/salasApi";
import CampoFormulario from "../../components/CampoFormulario";
import { LINEAS_TEMATICAS } from "../articulos/lineasTematicas";
import "../conferencias/ConferenciasPage.css";
import "./AgendaPage.css";
import AgendaSesionModal from "./components/AgendaSesionModal";

const FILTROS_INICIALES = { fecha: "", sala: "", linea_tematica: "" };

const formatearDia = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });



export default function AgendaConsultaPage() {
  const { id } = useParams();
  const [agenda, setAgenda] = useState(null);
  const [salas, setSalas] = useState([]);
  const [filtros, setFiltros] = useState(FILTROS_INICIALES);
  const [error, setError] = useState("");
  const esGestor = ["administrador", "comite"].includes(obtenerRolActivo());
  const [version, setVersion] = useState(0); // Al cambiar, se vuelve a cargar la agenda
  const [mensaje, setMensaje] = useState("");
  const [errorAccion, setErrorAccion] = useState("");
  const [pendientes, setPendientes] = useState(null); // Aprobados sin sesion que se advierten antes de publicar
  const [enviando, setEnviando] = useState(false);
  const [sesionAbiertaId, setSesionAbiertaId] = useState(null);


  useEffect(() => {
    getSalas()
      .then(({ data }) => setSalas(data))
      .catch(() => setSalas([]));
  }, []);

  useEffect(() => {
    const activos = Object.fromEntries(Object.entries(filtros).filter(([, valor]) => valor)); // Solo los que tienen valor
    getAgenda(id, activos)
      .then(({ data }) => {
        setAgenda(data);
        setError("");
      })
      .catch((err) => setError(err.response?.data?.detail || "No se pudo cargar la agenda."));
  }, [id, filtros, version]);

  const handleFiltro = (e) => {
    setFiltros({ ...filtros, [e.target.name]: e.target.value });
  };

  // Ejecuta publicar o despublicar y recarga la agenda para mostrar el estado nuevo
  const ejecutar = async (accion, texto) => {
    setMensaje("");
    setErrorAccion("");
    setEnviando(true);
    try {
      await accion();
      setMensaje(texto);
      setVersion(version + 1);
    } catch (err) {
      setErrorAccion(err.response?.data?.detail || "No se pudo completar la acción.");
    } finally {
      setEnviando(false);
      setPendientes(null);
    }
  };

  const publicar = () =>
    ejecutar(() => publicarAgenda(id), "La agenda quedó publicada. Los autores ya pueden consultarla.");

  // Antes de publicar se revisa si quedan aprobados sin sesion, para advertirlo
  const handlePublicar = async () => {
    setErrorAccion("");
    try {
      const { data } = await getArticulosPorAsignar(id);
      if (data.length > 0) {
        setPendientes(data.length);
      } else {
        publicar();
      }
    } catch {
      setErrorAccion("No se pudo revisar si quedan artículos sin sesión.");
    }
  };

  const handleDespublicar = () =>
    ejecutar(() => despublicarAgenda(id), "La agenda quedó sin publicar. Los autores ya no pueden verla.");

  const hayFiltros = Object.values(filtros).some(Boolean);

  const sesionAbierta = agenda?.sesiones.find((sesion) => sesion.id === sesionAbiertaId);

  return (
    <section className="conferencias-pagina">
      <div className="conferencias-encabezado">
        <div>
          <h1>Agenda</h1>
          {agenda && <p>{agenda.conferencia.nombre}</p>}
        </div>
        {agenda && (
          <div className="agenda-publicacion">
            <span className="conferencias-etiqueta">
              {agenda.conferencia.agenda_publicada ? "Publicada" : "Sin publicar"}
            </span>
            {esGestor && (agenda.conferencia.agenda_publicada ? (
              <button className="boton boton-secundario" type="button" disabled={enviando} onClick={handleDespublicar}>
                Despublicar
              </button>
            ) : (
              <button className="boton boton-principal" type="button" disabled={enviando} onClick={handlePublicar}>
                Publicar agenda
              </button>
            ))}
          </div>
        )}
      </div>

      {error && <p className="mensaje-error">{error}</p>}
      {mensaje && <p className="mensaje-exito">{mensaje}</p>}
      {errorAccion && <p className="mensaje-error">{errorAccion}</p>}

      {pendientes !== null && (
        <div className="agenda-confirmacion" role="alert">
          <p>
            {pendientes === 1
              ? "Queda 1 artículo aprobado sin sesión."
              : `Quedan ${pendientes} artículos aprobados sin sesión.`}{" "}
            Si publicas ahora, no aparecerán en la agenda. ¿Publicar de todos modos?
          </p>
          <div className="conferencia-modal-acciones">
            <button className="boton boton-secundario" type="button" onClick={() => setPendientes(null)}>
              Cancelar
            </button>
            <button className="boton boton-principal" type="button" disabled={enviando} onClick={publicar}>
              Sí, publicar
            </button>
          </div>
        </div>
      )}    
      {!agenda && !error && <p>Cargando agenda...</p>}

      {agenda && (
        <>
          <form className="agenda-filtros" onSubmit={(e) => e.preventDefault()}>
            <CampoFormulario
              id="filtro-fecha"
              name="fecha"
              etiqueta="Fecha"
              type="date"
              min={agenda.conferencia.fecha_inicio}
              max={agenda.conferencia.fecha_fin}
              value={filtros.fecha}
              onChange={handleFiltro}
            />
            <div className="campo">
              <label htmlFor="filtro-sala">Sala</label>
              <select id="filtro-sala" name="sala" value={filtros.sala} onChange={handleFiltro}>
                <option value="">Todas las salas</option>
                {salas.map((sala) => (
                  <option key={sala.id} value={sala.id}>{sala.nombre}</option>
                ))}
              </select>
            </div>
            <div className="campo">
              <label htmlFor="filtro-linea">Línea temática</label>
              <select id="filtro-linea" name="linea_tematica" value={filtros.linea_tematica} onChange={handleFiltro}>
                <option value="">Todas las líneas</option>
                {LINEAS_TEMATICAS.map((linea) => (
                  <option key={linea.valor} value={linea.valor}>{linea.texto}</option>
                ))}
              </select>
            </div>
            <button className="boton boton-secundario" type="button" disabled={!hayFiltros} onClick={() => setFiltros(FILTROS_INICIALES)}>
              Limpiar
            </button>
          </form>

          {agenda.sesiones.length === 0 && (
            <p>{hayFiltros ? "No hay sesiones con esos filtros." : "La agenda todavía no tiene sesiones."}</p>
          )}

          {agenda.sesiones.length > 0 && (
            <>
              <p className="agenda-ayuda">Toca una sesión para ver sus ponencias.</p>
              <div className="agenda-calendario-grilla">
                {agenda.sesiones.map((sesion) => {
                  const fecha = new Date(`${sesion.fecha}T00:00:00`);
                  const cantidad = sesion.ponencias.length;
                  return (
                    <button
                      key={sesion.id}
                      type="button"
                      className="agenda-hoja"
                      onClick={() => setSesionAbiertaId(sesion.id)}
                      aria-label={`Ver las ponencias de la sesión del ${formatearDia(sesion.fecha)} a las ${sesion.hora_inicio.slice(0, 5)}`}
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
                        <span className="agenda-hoja-cupo">{cantidad === 1 ? "1 ponencia" : `${cantidad} ponencias`}</span>
                      </span>
                    </button>
                  );
                })}
              </div>
            </>
          )}
        </>
      )}
    {sesionAbierta && <AgendaSesionModal sesion={sesionAbierta} onCerrar={() => setSesionAbiertaId(null)} />}
    </section>
  );
}