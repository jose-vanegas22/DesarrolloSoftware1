const MAX_SILLAS = 40; // Asi una sala grande no ocupa toda la pantalla

// Muestra la sala como un salon visto desde arriba: la tarima y sus sillas
export default function SalaTarjeta({ sala, onCambiarEstado }) {
  const sillas = Math.min(sala.capacidad, MAX_SILLAS);
  const accion = sala.activo ? "Desactivar" : "Activar";

  return (
    <article className={sala.activo ? "sala-tarjeta" : "sala-tarjeta sala-inactiva"}>
      <div className="sala-plano" aria-hidden="true">
        <div className="sala-tarima"></div>
        <span className="sala-nota">Tarima</span>
        <div className="sala-sillas">
          {Array.from({ length: sillas }, (_, indice) => (
            <span key={indice} className="sala-silla"></span>
          ))}
        </div>
        <span className="sala-nota">
          {sala.capacidad > MAX_SILLAS
            ? `Vista reducida: ${MAX_SILLAS} sillas = ${sala.capacidad} personas`
            : "Cada silla = 1 persona"}
        </span>
      </div>

      <div className="sala-datos">
        <div className="sala-titulo">
          <h2>{sala.nombre}</h2>
          <span className="sala-estado">
            <span className="sala-punto"></span>
            {sala.activo ? "Activa" : "Inactiva"}
          </span>
        </div>
        <div className="sala-capacidad">
          <span>Capacidad</span>
          <strong>{sala.capacidad} personas</strong>
        </div>
        <button
          className={sala.activo ? "boton boton-secundario" : "boton boton-secundario sala-activar"}
          type="button"
          aria-label={`${accion} ${sala.nombre}`}
          onClick={() => onCambiarEstado(sala)}
        >
          {accion}
        </button>
      </div>
    </article>
  );
}