import { useState } from "react";
import { entregarVersionCorregida, entregarVersionFinal } from "../../../api/articulosApi";

// Estados en los que el autor puede entregar (o volver a entregar) la version corregida
const ESTADOS_CORRECCION = ["aceptado", "correccion_avalada", "correccion_no_avalada"];
const TAMANO_MAXIMO_MB = 10;

// Misma revision que hace el backend, para avisar antes de subir el archivo
const validarPdf = (archivo) => {
  if (!archivo) return "Selecciona un archivo PDF.";
  if (!archivo.name.toLowerCase().endsWith(".pdf")) return "Solo se permiten archivos PDF.";
  if (archivo.size > TAMANO_MAXIMO_MB * 1024 * 1024) return `El PDF no puede superar ${TAMANO_MAXIMO_MB} MB.`;
  return "";
};

const mensajeDeError = (err) => {
  const datos = err.response?.data;
  if (typeof datos === "string") return datos;
  return [datos?.detail ?? Object.values(datos ?? {}).flat()[0] ?? "No se pudo entregar el archivo. Intenta de nuevo."].flat()[0];
};

// HU-20 y HU-21: el autor entrega la version corregida y, cuando la avalan, la version final con la cesion de derechos
export default function EntregaVersiones({ articulo, onEntregado }) {
  const [corregida, setCorregida] = useState(null);
  const [final, setFinal] = useState(null);
  const [cesion, setCesion] = useState(null);
  const [error, setError] = useState("");
  const [enviando, setEnviando] = useState(false);

  // Con una version final rechazada (HU-63) ya no se entrega otra corregida, solo otra final
  const puedeCorregir =
    ESTADOS_CORRECCION.includes(articulo.estado) && !articulo.tiene_version_final && !articulo.decision_final;
  const puedeEntregarFinal = articulo.estado === "correccion_avalada" && !articulo.tiene_version_final;

  if (!puedeCorregir && !puedeEntregarFinal && !articulo.tiene_version_final) return null;

  const enviar = async (accion, texto) => {
    setError("");
    setEnviando(true);
    try {
      await accion();
      onEntregado(texto);
    } catch (err) {
      setError(mensajeDeError(err));
    } finally {
      setEnviando(false);
    }
  };

  const handleCorregida = (event) => {
    event.preventDefault();
    const problema = validarPdf(corregida);
    if (problema) {
      setError(problema);
      return;
    }
    enviar(() => entregarVersionCorregida(articulo.id, corregida), "Versión corregida entregada correctamente.");
  };

  const handleFinal = (event) => {
    event.preventDefault();
    const problema = validarPdf(final) || (validarPdf(cesion) && `Cesión de derechos: ${validarPdf(cesion)}`);
    if (problema) {
      setError(problema);
      return;
    }
    enviar(
      () => entregarVersionFinal(articulo.id, final, cesion),
      "Versión final y cesión de derechos entregadas correctamente.",
    );
  };

  return (
    <div className="detalle-tarjeta">
      <h2>Versiones del artículo</h2>

      {articulo.tiene_version_final && (
        <p className="detalle-texto">Ya entregaste la versión final y la cesión de derechos.</p>
      )}

      {puedeCorregir && (
        <form className="detalle-reemplazo" onSubmit={handleCorregida}>
          <h3>{articulo.version_corregida_vigente ? "Entregar otra versión corregida" : "Entregar versión corregida"}</h3>
          {articulo.estado !== "aceptado" && (
            <p className="detalle-aviso">Si entregas otra versión, los revisores deberán avalarla de nuevo.</p>
          )}
          <div className="campo">
            <label htmlFor="pdf-corregido">PDF corregido (máximo 10 MB)</label>
            <input
              id="pdf-corregido"
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => setCorregida(event.target.files?.[0] ?? null)}
            />
          </div>
          <button className="boton boton-principal" type="submit" disabled={!corregida || enviando}>
            {enviando ? "Entregando..." : "Entregar versión corregida"}
          </button>
        </form>
      )}

      {puedeEntregarFinal && (
        <form className="detalle-reemplazo" onSubmit={handleFinal}>
          <h3>{articulo.decision_final ? "Entregar de nuevo la versión final" : "Entregar versión final"}</h3>
          <p className="detalle-aviso">
            {articulo.decision_final
              ? "El comité rechazó la versión final. Sube el PDF corregido y la cesión de derechos firmada."
              : "La corrección fue avalada. Sube el PDF final y la cesión de derechos firmada."}
          </p>
          <div className="campo">
            <label htmlFor="pdf-final">PDF final (máximo 10 MB)</label>
            <input
              id="pdf-final"
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => setFinal(event.target.files?.[0] ?? null)}
            />
          </div>
          <div className="campo">
            <label htmlFor="pdf-cesion">Cesión de derechos firmada (PDF, máximo 10 MB)</label>
            <input
              id="pdf-cesion"
              type="file"
              accept="application/pdf,.pdf"
              onChange={(event) => setCesion(event.target.files?.[0] ?? null)}
            />
          </div>
          <button className="boton boton-principal" type="submit" disabled={!final || !cesion || enviando}>
            {enviando ? "Entregando..." : "Entregar versión final"}
          </button>
        </form>
      )}

      {error && <p className="mensaje-error">{error}</p>}
    </div>
  );
}
