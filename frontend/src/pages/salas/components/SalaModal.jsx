import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createSala } from "../../../api/salasApi";
import CampoFormulario from "../../../components/CampoFormulario";

export default function SalaModal({ onCerrar, onGuardado }) {
  const [formulario, setFormulario] = useState({ nombre: "", capacidad: "" });
  const [errores, setErrores] = useState({});
  const [enviando, setEnviando] = useState(false);
  const modalRef = useRef(null);

  useEffect(() => {
    modalRef.current.showModal();
  }, []);

  const handleChange = (e) => {
    setFormulario({ ...formulario, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setErrores({});
    setEnviando(true);

    try {
      await createSala(formulario);
      onGuardado();
    } catch (err) {
      const datos = err.response?.data;
      setErrores(typeof datos === "object" && datos !== null
        ? datos
        : { general: ["No se pudo registrar la sala. Intenta de nuevo."] });
      setEnviando(false);
    }
  };

  const mostrarError = (campo) => errores[campo] && <p className="mensaje-error">{[errores[campo]].flat()[0]}</p>;

  return (
    <dialog className="conferencia-modal" ref={modalRef} onCancel={onCerrar}>
      <form onSubmit={handleSubmit}>
        <div className="conferencia-modal-encabezado">
          <h2>Registrar sala</h2>
          <button className="conferencia-modal-cerrar" type="button" aria-label="Cerrar" onClick={onCerrar}>
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <div>
          <CampoFormulario id="sala-nombre" name="nombre" etiqueta="Nombre" value={formulario.nombre} onChange={handleChange} maxLength={100} required />
          {mostrarError("nombre")}
        </div>

        <div>
          <CampoFormulario id="sala-capacidad" name="capacidad" etiqueta="Capacidad" type="number" min="1" value={formulario.capacidad} onChange={handleChange} required />
          {mostrarError("capacidad")}
        </div>

        {mostrarError("detail")}
        {mostrarError("general")}

        <div className="conferencia-modal-acciones">
          <button className="boton boton-secundario" type="button" onClick={onCerrar}>Cancelar</button>
          <button className="boton boton-principal" type="submit" disabled={enviando}>
            {enviando ? "Guardando..." : "Guardar sala"}
          </button>
        </div>
      </form>
    </dialog>
  );
}