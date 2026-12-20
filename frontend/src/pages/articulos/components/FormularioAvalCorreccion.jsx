import { useState } from "react";
import { registrarAvalCorreccion } from "../../../api/articulosApi";

export default function FormularioAvalCorreccion({
  articuloId,
  versionId,
  estadoArticulo,
  avalRegistrado = null,
  puedeAvalar = true,
  motivoBloqueo = "",
  onAvalRegistrado,
}) {
  const [decision, setDecision] = useState("");
  const [comentarios, setComentarios] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [error, setError] = useState("");
  const [registrada, setRegistrada] = useState(null);

  const avalActual = registrada || avalRegistrado;
  const habilitado =
    puedeAvalar &&
    !avalActual &&
    // El tercer revisor puede votar aunque con dos votos iguales el estado ya haya cambiado
    ["aceptado", "correccion_avalada", "correccion_no_avalada"].includes(estadoArticulo) &&
    Boolean(versionId);

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (enviando || avalActual) return;

    if (!versionId) {
      setError("No hay una versión corregida disponible para avalar.");
      return;
    }

    if (!decision || !comentarios.trim()) {
      setError("Selecciona una decisión y escribe tus comentarios sobre la versión corregida.");
      return;
    }

    setEnviando(true);
    setError("");

    try {
      const { data } = await registrarAvalCorreccion(articuloId, {
        version: Number(versionId),
        decision, // "avala" | "no_avala"
        comentarios: comentarios.trim(),
      });
      setRegistrada(data);
      setDecision("");
      setComentarios("");
      if (onAvalRegistrado) {
        onAvalRegistrado(data);
      }
    } catch (err) {
      const datos = err.response?.data;
      setError(
        typeof datos === "string"
          ? datos
          : datos?.detail ||
              Object.values(datos || {}).flat().join(" ") ||
              "No se pudo registrar el aval de la versión corregida. Intenta de nuevo."
      );
    } finally {
      setEnviando(false);
    }
  };

  return (
    <section className="detalle-tarjeta evaluacion-tarjeta">
      <h2>Aval de versión corregida</h2>

      {avalActual ? (
        <>
          <p className="mensaje-exito" role="status">
            Tu aval sobre la versión corregida quedó registrado.
          </p>
          <p>
            <strong>Decisión:</strong>{" "}
            {avalActual.decision === "avala" ? "Avala" : "No avala"}
          </p>
          <h3>Comentarios</h3>
          <p className="detalle-texto">{avalActual.comentarios}</p>
        </>
      ) : habilitado ? (
        <form className="evaluacion-formulario" onSubmit={handleSubmit}>
          <p className="detalle-texto">
            Revisa la versión corregida antes de enviar. El aval se registra una sola vez y no se puede modificar.
          </p>
          <fieldset disabled={enviando}>
            <div className="campo">
              <label htmlFor="aval-correccion-decision">Decisión</label>
              <select
                id="aval-correccion-decision"
                required
                value={decision}
                onChange={(e) => setDecision(e.target.value)}
              >
                <option value="">Selecciona una decisión</option>
                <option value="avala">Avalar</option>
                <option value="no_avala">No avalar</option>
              </select>
            </div>
            <div className="campo">
              <label htmlFor="aval-correccion-comentarios">Comentarios</label>
              <textarea
                id="aval-correccion-comentarios"
                required
                rows={7}
                value={comentarios}
                onChange={(e) => setComentarios(e.target.value)}
              />
            </div>
            {error && (
              <p className="mensaje-error" role="alert">
                {error}
              </p>
            )}
            <button className="boton boton-principal" type="submit">
              {enviando ? "Registrando..." : "Registrar aval"}
            </button>
          </fieldset>
        </form>
      ) : (
        <p className="detalle-texto">
          {motivoBloqueo ||
            (!versionId
              ? "Aún no hay una versión corregida disponible para avalar."
              : "El aval de la versión corregida no está disponible en este momento.")}
        </p>
      )}
    </section>
  );
}