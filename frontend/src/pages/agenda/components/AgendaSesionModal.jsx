import { X } from "lucide-react";
import { useEffect, useRef } from "react";

const formatearFecha = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });

// Solo lectura: las ponencias de la sesion en el orden en que se presentan
export default function AgendaSesionModal({ sesion, onCerrar }) {
  const modalRef = useRef(null);

  useEffect(() => {
    modalRef.current.showModal();
  }, []);

  return (
    <dialog className="conferencia-modal" ref={modalRef} onCancel={onCerrar}>
      <div className="agenda-modal">
        <div className="conferencia-modal-encabezado">
          <div>
            <h2>{sesion.linea_tematica_nombre}</h2>
            <p className="conferencia-modal-subtitulo">
              {formatearFecha(sesion.fecha)} · {sesion.hora_inicio.slice(0, 5)} a {sesion.hora_fin.slice(0, 5)} · {sesion.sala_nombre}
            </p>
          </div>
          <button className="conferencia-modal-cerrar" type="button" aria-label="Cerrar" onClick={onCerrar}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        {sesion.ponencias.length === 0 ? (
          <p className="agenda-ayuda">Esta sesión todavía no tiene ponencias.</p>
        ) : (
          <ol className="agenda-programa">
            {sesion.ponencias.map((ponencia) => (
              <li key={ponencia.id}>
                <strong>{ponencia.hora_inicio.slice(0, 5)}</strong>
                <div>
                  <span className="agenda-programa-titulo">{ponencia.titulo}</span>
                  <span className="agenda-ayuda">{ponencia.autores.join(", ")}</span>
                  <span className="agenda-ayuda">Hasta las {ponencia.hora_fin.slice(0, 5)}</span>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>
    </dialog>
  );
}