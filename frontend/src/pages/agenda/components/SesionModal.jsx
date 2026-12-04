import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { getSalas } from "../../../api/salasApi";
import CampoFormulario from "../../../components/CampoFormulario";
import { LINEAS_TEMATICAS } from "../../articulos/lineasTematicas";
import { createSesion, updateSesion } from "../../../api/agendaApi";
import { DURACION_PONENCIA, totalCupos } from "../agendaUtils";


const MAX_PONENCIAS = 8;

const FORMULARIO_INICIAL = { fecha: "", hora_inicio: "", ponencias: "1", sala: "", linea_tematica: "" };

// Suma minutos a una hora "HH:MM" y devuelve otra "HH:MM"
const sumarMinutos = (hora, minutos) => {
  const [h, m] = hora.split(":").map(Number);
  const total = h * 60 + m + minutos;
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
};

export default function SesionModal({ conferencia, sesion, onCerrar, onGuardado }) {
  const editando = Boolean(sesion);
  const [formulario, setFormulario] = useState(() => (editando
    ? {
        fecha: sesion.fecha,
        hora_inicio: sesion.hora_inicio.slice(0, 5),
        ponencias: String(totalCupos(sesion)),
        sala: String(sesion.sala),
        linea_tematica: sesion.linea_tematica,
      }
    : FORMULARIO_INICIAL));
  // Al editar no se puede achicar por debajo de las ponencias ni cambiar la linea si ya tiene ponencias
  const minimoPonencias = editando ? Math.max(sesion.ponencias.length, 1) : 1;
  const lineaBloqueada = editando && sesion.ponencias.length > 0;
  const [salas, setSalas] = useState([]);
  const [errores, setErrores] = useState({});
  const [enviando, setEnviando] = useState(false);
  const modalRef = useRef(null);

  useEffect(() => {
    modalRef.current.showModal();
    getSalas({ activo: true }) // Solo se pueden usar salas activas
      .then(({ data }) => setSalas(data))
      .catch(() => setErrores({ general: ["No se pudieron cargar las salas."] }));
  }, []);

  const handleChange = (e) => {
    setFormulario({ ...formulario, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrores({});
    setEnviando(true);

    try {
      const { ponencias, ...resto } = formulario;
      const datos = { ...resto, hora_fin: sumarMinutos(formulario.hora_inicio, ponencias * DURACION_PONENCIA) };
      if (editando) {
        await updateSesion(sesion.id, datos);
      } else {
        await createSesion({ ...datos, evento: conferencia.id });
      }
      onGuardado();
    } catch (err) {
      const datos = err.response?.data;
      setErrores(typeof datos === "object" && datos !== null
        ? datos
        : { general: ["No se pudo guardar la sesión. Intenta de nuevo."] });
      setEnviando(false);
    }
  };

  const mostrarError = (campo) => errores[campo] && <p className="mensaje-error">{[errores[campo]].flat()[0]}</p>;

  const horaFin = formulario.hora_inicio
    ? sumarMinutos(formulario.hora_inicio, formulario.ponencias * DURACION_PONENCIA)
    : "";

  return (
    <dialog className="conferencia-modal" ref={modalRef} onCancel={onCerrar}>
      <form onSubmit={handleSubmit}>
        <div className="conferencia-modal-encabezado">
          <div>
            <h2>{editando ? "Editar sesión" : "Crear sesión"}</h2>
            <p className="conferencia-modal-subtitulo">Cada ponencia dura 45 minutos. La hora de fin se calcula según la cantidad de ponencias.</p>
          </div>
          <button className="conferencia-modal-cerrar" type="button" aria-label="Cerrar" onClick={onCerrar}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div>
          <CampoFormulario id="sesion-fecha" name="fecha" etiqueta="Fecha" type="date" min={conferencia.fecha_inicio} max={conferencia.fecha_fin} value={formulario.fecha} onChange={handleChange} required />
          {mostrarError("fecha")}
        </div>

        <div className="conferencia-modal-fechas">
          <div>
            <CampoFormulario id="sesion-inicio" name="hora_inicio" etiqueta="Hora de inicio" type="time" value={formulario.hora_inicio} onChange={handleChange} required />
            {mostrarError("hora_inicio")}
          </div>
          <div>
            <div className="campo">
              <label htmlFor="sesion-ponencias">Ponencias</label>
              <select id="sesion-ponencias" name="ponencias" value={formulario.ponencias} onChange={handleChange} required>
                {Array.from({ length: MAX_PONENCIAS }, (_, i) => i + 1).filter((cantidad) => cantidad >= minimoPonencias).map((cantidad) => (
                  <option key={cantidad} value={cantidad}>
                    {cantidad} ({cantidad * DURACION_PONENCIA} min)
                  </option>
                ))}
              </select>
            </div>
            {horaFin && <p className="conferencia-modal-subtitulo">Termina a las {horaFin}</p>}
            {mostrarError("hora_fin")}
          </div>
        </div>

        <div>
          <div className="campo">
            <label htmlFor="sesion-sala">Sala</label>
            <select id="sesion-sala" name="sala" value={formulario.sala} onChange={handleChange} required>
              <option value="">Selecciona una sala</option>
              {salas.map((sala) => (
                <option key={sala.id} value={sala.id}>{sala.nombre} ({sala.capacidad} personas)</option>
              ))}
            </select>
          </div>
          {mostrarError("sala")}
        </div>

        <div>
          <div className="campo">
            <label htmlFor="sesion-linea">Línea temática</label>
            <select id="sesion-linea" name="linea_tematica" value={formulario.linea_tematica} onChange={handleChange} disabled={lineaBloqueada} required>
              <option value="">Selecciona una línea</option>
              {LINEAS_TEMATICAS.map((linea) => (
                <option key={linea.valor} value={linea.valor}>{linea.texto}</option>
              ))}
            </select>
          </div>
          {lineaBloqueada && <p className="conferencia-modal-subtitulo">No se puede cambiar porque la sesión ya tiene ponencias.</p>}
          {mostrarError("linea_tematica")}
        </div>

        {mostrarError("non_field_errors")}
        {mostrarError("detail")}
        {mostrarError("general")}

        <div className="conferencia-modal-acciones">
          <button className="boton boton-secundario" type="button" onClick={onCerrar}>Cancelar</button>
          <button className="boton boton-principal" type="submit" disabled={enviando}>
            {enviando ? "Guardando..." : "Guardar sesión"}
          </button>
        </div>
      </form>
    </dialog>
  );
}