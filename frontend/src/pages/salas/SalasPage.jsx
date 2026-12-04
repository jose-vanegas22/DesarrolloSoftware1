import { Plus } from "lucide-react";
import { useEffect, useState } from "react";
import { activarSala, desactivarSala, getSalas } from "../../api/salasApi";
import SalaModal from "./components/SalaModal";
import "../conferencias/ConferenciasPage.css";
import SalaTarjeta from "./components/SalaTarjeta";
import "./SalasPage.css";


export default function SalasPage() {
  const [salas, setSalas] = useState([]);
  const [cargando, setCargando] = useState(true);
  const [error, setError] = useState("");
  const [mensaje, setMensaje] = useState("");
  const [creando, setCreando] = useState(false);
  const [version, setVersion] = useState(0); // Al cambiar, se vuelve a cargar la lista

  useEffect(() => {
    getSalas()
      .then(({ data }) => setSalas(data))
      .catch(() => setError("No se pudieron cargar las salas."))
      .finally(() => setCargando(false));
  }, [version]);

  const handleGuardado = () => {
    setCreando(false);
    setMensaje("Sala registrada correctamente.");
    setVersion(version + 1);
  };

  const handleCambiarEstado = async (sala) => {
    setError("");
    setMensaje("");
    try {
      if (sala.activo) {
        await desactivarSala(sala.id);
      } else {
        await activarSala(sala.id);
      }
      setMensaje(`La sala ${sala.nombre} quedó ${sala.activo ? "inactiva" : "activa"}.`);
      setVersion(version + 1);
    } catch (err) {
      setError(err.response?.data?.detail || "No se pudo cambiar el estado de la sala.");
    }
  };

  const activas = salas.filter((sala) => sala.activo).length;


  return (
    <section className="conferencias-pagina">
      <div className="conferencias-encabezado">
        <div>
          <h1>Salas</h1>
          {salas.length > 0 && <p className="sala-resumen">{salas.length} salas · {activas} activas</p>}
        </div>

        <button className="boton boton-principal" type="button" onClick={() => setCreando(true)}>
          <Plus size={16} aria-hidden="true" />
          Registrar sala
        </button>
      </div>

      {mensaje && <p className="mensaje-exito">{mensaje}</p>}
      {error && <p className="mensaje-error">{error}</p>}
      {cargando && <p>Cargando salas...</p>}
      {!cargando && !error && salas.length === 0 && <p>No hay salas registradas.</p>}
      {!cargando && salas.length > 0 && (
        <div className="salas-grilla">
          {salas.map((sala) => (
            <SalaTarjeta key={sala.id} sala={sala} onCambiarEstado={handleCambiarEstado} />
          ))}
        </div>
      )}

      {creando && <SalaModal onCerrar={() => setCreando(false)} onGuardado={handleGuardado} />}
    </section>
  );
}