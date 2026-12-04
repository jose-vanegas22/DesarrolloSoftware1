import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { deleteSesion, moverPonencia, retirarPonencia } from "../../../api/agendaApi";
import { cuposLibres, espaciosDeSesion } from "../agendaUtils";

const formatearFecha = (fecha, opciones) => new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", opciones);

// Muestra los espacios de 45 minutos de la sesion y permite editarla, eliminarla, y mover o retirar sus ponencias
export default function PonenciasModal({ sesion, sesiones, onCerrar, onEditar, onCambio }) {
  const [moviendo, setMoviendo] = useState(null); // Id de la ponencia que se esta moviendo
  const [destino, setDestino] = useState("");
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);
  const modalRef = useRef(null);
  const [confirmacion, setConfirmacion] = useState(null); // Accion que espera que el usuario la confirme


  useEffect(() => {
    modalRef.current.showModal();
  }, []);

  // Una ponencia solo se puede mover a otra sesion de la misma linea con espacio libre
  const destinos = sesiones.filter(
    (otra) => otra.id !== sesion.id && otra.linea_tematica === sesion.linea_tematica && cuposLibres(otra) > 0,
  );

  // Ejecuta una accion contra la API y, si sale bien, avisa a la pagina para recargar
  const ejecutar = async (accion, mensaje) => {
    setError("");
    setEnviando(true);
    try {
      await accion();
      setMoviendo(null);
      setDestino("");
      onCambio(mensaje);
    } catch (err) {
      const datos = err.response?.data;
      setError([datos?.articulo ?? datos?.detail ?? "No se pudo completar la acción."].flat()[0]);
    } finally {
      setEnviando(false);
      setConfirmacion(null);
    }
  };

  const handleRetirar = (ponencia) => setConfirmacion({
    pregunta: `¿Retirar "${ponencia.titulo}" de la agenda? El artículo volverá a quedar sin sesión.`,
    boton: "Sí, retirar",
    accion: () => retirarPonencia(ponencia.id),
    mensaje: `"${ponencia.titulo}" se retiró de la agenda.`,
  });

  const handleEliminar = () => setConfirmacion({
    pregunta: "¿Eliminar esta sesión de la agenda? Esta acción no se puede deshacer.",
    boton: "Sí, eliminar",
    accion: () => deleteSesion(sesion.id),
    mensaje: "Sesión eliminada correctamente.",
  });


  return (
    <dialog className="conferencia-modal" ref={modalRef} onCancel={onCerrar}>
      <div className="agenda-modal">
        <div className="conferencia-modal-encabezado">
          <div>
            <h2>{sesion.linea_tematica_nombre}</h2>
            <p className="conferencia-modal-subtitulo">
              {formatearFecha(sesion.fecha, { weekday: "long", day: "numeric", month: "long" })} ·{" "}
              {sesion.hora_inicio.slice(0, 5)} a {sesion.hora_fin.slice(0, 5)} · {sesion.sala_nombre}
            </p>
          </div>
          <button className="conferencia-modal-cerrar" type="button" aria-label="Cerrar" onClick={onCerrar}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <ul className="agenda-espacios">
          {espaciosDeSesion(sesion).map(({ hora, ponencia }) => (
            <li key={hora} className={ponencia ? "" : "agenda-espacio-libre"}>
              <strong>{hora}</strong>
              <span className="agenda-espacio-titulo">{ponencia ? ponencia.titulo : "Espacio libre"}</span>

              {ponencia && (
                <span className="agenda-espacio-acciones">
                  <button
                    className="boton boton-secundario agenda-boton-pequeno"
                    type="button"
                    onClick={() => { setMoviendo(ponencia.id); setDestino(""); }}
                  >
                    Mover
                  </button>
                  <button
                    className="boton boton-secundario agenda-boton-pequeno"
                    type="button"
                    disabled={enviando}
                    onClick={() => handleRetirar(ponencia)}
                  >
                    Retirar
                  </button>
                </span>
              )}

              {ponencia && moviendo === ponencia.id && (
                <div className="agenda-mover">
                  {destinos.length === 0 ? (
                    <span className="conferencia-modal-subtitulo">No hay otras sesiones de esta línea con cupo.</span>
                  ) : (
                    <>
                      <div className="campo">
                        <select
                          aria-label={`Sesión destino para ${ponencia.titulo}`}
                          value={destino}
                          onChange={(e) => setDestino(e.target.value)}
                        >
                          <option value="">Selecciona la sesión destino</option>
                          {destinos.map((otra) => (
                            <option key={otra.id} value={otra.id}>
                              {formatearFecha(otra.fecha, { weekday: "short", day: "2-digit", month: "short" })}{" "}
                              {otra.hora_inicio.slice(0, 5)} · {otra.sala_nombre} ({cuposLibres(otra)} libres)
                            </option>
                          ))}
                        </select>
                      </div>
                      <button
                        className="boton boton-principal agenda-boton-pequeno"
                        type="button"
                        disabled={!destino || enviando}
                        onClick={() => ejecutar(() => moverPonencia(ponencia.id, destino), `"${ponencia.titulo}" se movió de sesión.`)}
                      >
                        Confirmar
                      </button>
                    </>
                  )}
                  <button className="boton boton-secundario agenda-boton-pequeno" type="button" onClick={() => setMoviendo(null)}>
                    Cancelar
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>

        {error && <p className="mensaje-error">{error}</p>}

        {confirmacion ? (
          <div className="agenda-confirmacion" role="alert">
            <p>{confirmacion.pregunta}</p>
            <div className="conferencia-modal-acciones">
              <button className="boton boton-secundario" type="button" onClick={() => setConfirmacion(null)}>
                Cancelar
              </button>
              <button
                className="boton boton-principal"
                type="button"
                disabled={enviando}
                onClick={() => ejecutar(confirmacion.accion, confirmacion.mensaje)}
              >
                {enviando ? "Procesando..." : confirmacion.boton}
              </button>
            </div>
          </div>
        ) : (
          <div className="conferencia-modal-acciones">
            <button className="boton boton-secundario" type="button" disabled={enviando} onClick={handleEliminar}>
              Eliminar sesión
            </button>
            <button className="boton boton-principal" type="button" onClick={onEditar}>
              Editar sesión
            </button>
          </div>
        )}
      </div>
    </dialog>
  );
}