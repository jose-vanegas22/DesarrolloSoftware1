import { useEffect, useState } from "react";
import { useParams } from "react-router";
import { getAgenda } from "../../api/agendaApi";
import { getSalas } from "../../api/salasApi";
import CampoFormulario from "../../components/CampoFormulario";
import { LINEAS_TEMATICAS } from "../articulos/lineasTematicas";
import "../conferencias/ConferenciasPage.css";
import "./AgendaPage.css";

const FILTROS_INICIALES = { fecha: "", sala: "", linea_tematica: "" };

const formatearDia = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });

// Agrupa las sesiones por fecha; como ya vienen ordenadas, los dias quedan en orden
const agruparPorDia = (sesiones) =>
  sesiones.reduce((dias, sesion) => {
    (dias[sesion.fecha] ??= []).push(sesion);
    return dias;
  }, {});

export default function AgendaConsultaPage() {
  const { id } = useParams();
  const [agenda, setAgenda] = useState(null);
  const [salas, setSalas] = useState([]);
  const [filtros, setFiltros] = useState(FILTROS_INICIALES);
  const [error, setError] = useState("");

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
  }, [id, filtros]);

  const handleFiltro = (e) => {
    setFiltros({ ...filtros, [e.target.name]: e.target.value });
  };

  const hayFiltros = Object.values(filtros).some(Boolean);

  return (
    <section className="conferencias-pagina">
      <div className="conferencias-encabezado">
        <div>
          <h1>Agenda</h1>
          {agenda && <p>{agenda.conferencia.nombre}</p>}
        </div>
        {agenda && (
          <span className="conferencias-etiqueta">
            {agenda.conferencia.agenda_publicada ? "Publicada" : "Sin publicar"}
          </span>
        )}
      </div>

      {error && <p className="mensaje-error">{error}</p>}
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

          {Object.entries(agruparPorDia(agenda.sesiones)).map(([fecha, sesionesDelDia]) => (
            <div key={fecha} className="agenda-dia">
              <h2 className="agenda-dia-titulo">{formatearDia(fecha)}</h2>
              <div className="agenda-dia-sesiones">
                {sesionesDelDia.map((sesion) => (
                  <article key={sesion.id} className="agenda-sesion">
                    <header className="agenda-sesion-encabezado">
                      <strong>{sesion.hora_inicio.slice(0, 5)} a {sesion.hora_fin.slice(0, 5)}</strong>
                      <span className="agenda-sesion-sala">{sesion.sala_nombre}</span>
                      <span className="agenda-hoja-linea">{sesion.linea_tematica_nombre}</span>
                    </header>
                    {sesion.ponencias.length === 0 ? (
                      <p className="agenda-ayuda">Sin ponencias asignadas.</p>
                    ) : (
                      <ul className="agenda-programa">
                        {sesion.ponencias.map((ponencia) => (
                          <li key={ponencia.id}>
                            <strong>{ponencia.hora_inicio.slice(0, 5)}</strong>
                            <div>
                              <span className="agenda-programa-titulo">{ponencia.titulo}</span>
                              <span className="agenda-ayuda">{ponencia.autores.join(", ")}</span>
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </article>
                ))}
              </div>
            </div>
          ))}
        </>
      )}
    </section>
  );
}