import { useState } from "react";
import { decidirVersionFinal } from "../../../api/articulosApi";

// HU-63: un miembro del comite aprueba o rechaza la version final. Al rechazar el comentario es obligatorio.
export default function FormularioDecisionFinal({ articuloId, onDecidido }) {
  const [decision, setDecision] = useState("");
  const [comentario, setComentario] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (decision === "rechazar" && !comentario.trim()) {
      setError("Explica por qué rechazas la versión final.");
      return;
    }
    setEnviando(true);
    setError("");
    try {
      await decidirVersionFinal(articuloId, { decision, comentario: comentario.trim() });
      onDecidido(decision === "aprobar" ? "Versión final aprobada para publicación." : "Versión final rechazada.");
    } catch (err) {
      const datos = err.response?.data;
      setError(datos?.detail || Object.values(datos || {}).flat().join(" ") || "No se pudo registrar la decisión.");
    } finally {
      setEnviando(false);
    }
  };

  return (
    <section className="detalle-tarjeta">
      <h2>Decisión sobre la versión final</h2>
      <form className="evaluacion-formulario" onSubmit={handleSubmit}>
        <p className="detalle-texto">
          Revisa el PDF final y la cesión de derechos en Documentos. Basta con una decisión y no se puede modificar.
        </p>
        <fieldset disabled={enviando}>
          <div className="campo">
            <label htmlFor="decision-final">Decisión</label>
            <select id="decision-final" required value={decision} onChange={(e) => setDecision(e.target.value)}>
              <option value="">Selecciona una decisión</option>
              <option value="aprobar">Aprobar para publicación</option>
              <option value="rechazar">Rechazar</option>
            </select>
          </div>
          <div className="campo">
            <label htmlFor="decision-final-comentario">
              Comentario {decision === "rechazar" ? "(obligatorio)" : "(opcional)"}
            </label>
            <textarea
              id="decision-final-comentario"
              rows={5}
              required={decision === "rechazar"}
              value={comentario}
              onChange={(e) => setComentario(e.target.value)}
            />
          </div>
          {error && <p className="mensaje-error" role="alert">{error}</p>}
          <button className="boton boton-principal" type="submit">
            {enviando ? "Registrando..." : "Registrar decisión"}
          </button>
        </fieldset>
      </form>
    </section>
  );
}
