import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import { espaciosDeSesion } from "../agendaUtils";

const formatearFecha = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long" });

// Muestra los espacios de 45 minutos de la sesion: cada uno con su articulo o libre
export default function PonenciasModal({ sesion, onCerrar }) {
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

        <ul className="agenda-espacios">
          {espaciosDeSesion(sesion).map((espacio) => (
            <li key={espacio.hora} className={espacio.ponencia ? "" : "agenda-espacio-libre"}>
              <strong>{espacio.hora}</strong>
              <span>{espacio.ponencia ? espacio.ponencia.titulo : "Espacio libre"}</span>
            </li>
          ))}
        </ul>

        <p className="conferencia-modal-subtitulo">
          Cada ponencia dura 45 minutos. Los espacios libres se llenan desde "Artículos aceptados por asignar".
        </p>
      </div>
    </dialog>
  );
}