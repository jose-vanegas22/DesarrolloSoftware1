import { useState } from "react";
import { responderAsignacion } from "../../../api/articulosApi";

// HU-74: el revisor acepta o rechaza su asignacion antes de evaluar. Al rechazar indica el motivo.
export default function RespuestaAsignacion({ articuloId, asignacion, onRespondida }) {
  const [rechazando, setRechazando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState("");

  const responder = async (respuesta) => {
    if (respuesta === "rechazar" && !motivo.trim()) {
      setError("Indica el motivo por el que rechazas la asignación.");
      return;
    }
    setEnviando(true);
    setError("");
    try {
      await responderAsignacion(articuloId, { respuesta, motivo: motivo.trim() });
      onRespondida(respuesta === "aceptar" ? "Aceptaste la asignación. Ya puedes evaluar el artículo." : "Rechazaste la asignación.");
    } catch (err) {
      const datos = err.response?.data;
      setError(datos?.detail || Object.values(datos || {}).flat().join(" ") || "No se pudo registrar tu respuesta.");
    } finally {
      setEnviando(false);
    }
  };

  if (asignacion.estado === "rechazada") {
    return (
      <section className="detalle-tarjeta">
        <h2>Tu asignación</h2>
        <p className="detalle-texto">Rechazaste la revisión de este artículo. Motivo: {asignacion.motivo_rechazo}</p>
      </section>
    );
  }

  return (
    <section className="detalle-tarjeta">
      <h2>Tu asignación</h2>
      <p className="detalle-texto">Te asignaron este artículo. Acepta para poder evaluarlo o recházalo indicando el motivo.</p>
      {rechazando && (
        <div className="campo">
          <label htmlFor="motivo-rechazo">Motivo del rechazo</label>
          <textarea id="motivo-rechazo" rows={4} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        </div>
      )}
      {error && <p className="mensaje-error" role="alert">{error}</p>}
      <div className="conferencia-modal-acciones">
        {rechazando ? (
          <>
            <button className="boton boton-secundario" type="button" disabled={enviando} onClick={() => setRechazando(false)}>
              Cancelar
            </button>
            <button className="boton boton-principal" type="button" disabled={enviando} onClick={() => responder("rechazar")}>
              {enviando ? "Enviando..." : "Confirmar rechazo"}
            </button>
          </>
        ) : (
          <>
            <button className="boton boton-secundario" type="button" disabled={enviando} onClick={() => setRechazando(true)}>
              Rechazar
            </button>
            <button className="boton boton-principal" type="button" disabled={enviando} onClick={() => responder("aceptar")}>
              {enviando ? "Enviando..." : "Aceptar"}
            </button>
          </>
        )}
      </div>
    </section>
  );
}
