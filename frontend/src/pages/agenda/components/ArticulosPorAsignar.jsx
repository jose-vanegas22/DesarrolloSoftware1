import { useState } from "react";
import { asignarPonencia } from "../../../api/agendaApi";
import { cuposLibres } from "../agendaUtils";




const formatearFecha = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { weekday: "short", day: "2-digit", month: "short" });

export default function ArticulosPorAsignar({ articulos, sesiones, onAsignado }) {
  const [seleccion, setSeleccion] = useState({}); // Sesion elegida para cada articulo
  const [errores, setErrores] = useState({});
  const [enviando, setEnviando] = useState(null);

  const handleAsignar = async (articulo) => {
    setErrores({ ...errores, [articulo.id]: "" });
    setEnviando(articulo.id);
    try {
      await asignarPonencia(seleccion[articulo.id], articulo.id);
      onAsignado(articulo.titulo);
    } catch (err) {
      const datos = err.response?.data;
      const mensaje = [datos?.articulo ?? datos?.detail ?? "No se pudo asignar el artículo."].flat()[0];
      setErrores({ ...errores, [articulo.id]: mensaje });
    } finally {
      setEnviando(null);
    }
  };

  return (
    <>
      <h2 className="agenda-subtitulo">Artículos aprobados por asignar</h2>
      {articulos.length === 0 ? (
        <p>No hay artículos aprobados para publicación pendientes de asignar.</p>
      ) : (
        <div className="conferencias-tabla">
          <table>
            <thead>
              <tr>
                <th>Artículo</th>
                <th>Línea temática</th>
                <th>Sesión</th>
                <th>Acción</th>
              </tr>
            </thead>
            <tbody>
              {articulos.map((articulo) => {
                const opciones = sesiones.filter(
                  (sesion) => sesion.linea_tematica === articulo.linea_tematica && cuposLibres(sesion) > 0,
                );
                return (
                  <tr key={articulo.id}>
                    <td className="conferencias-nombre">
                      {articulo.titulo}
                      {errores[articulo.id] && <p className="mensaje-error">{errores[articulo.id]}</p>}
                    </td>
                    <td className="conferencias-fecha">{articulo.linea_tematica_nombre}</td>
                    <td>
                      {opciones.length === 0 ? (
                        <span className="conferencias-fecha">No hay sesiones de esta línea con cupo</span>
                      ) : (
                        <div className="campo">
                          <select
                            aria-label={`Sesión para ${articulo.titulo}`}
                            value={seleccion[articulo.id] ?? ""}
                            onChange={(e) => setSeleccion({ ...seleccion, [articulo.id]: e.target.value })}
                          >
                            <option value="">Selecciona una sesión</option>
                            {opciones.map((sesion) => (
                              <option key={sesion.id} value={sesion.id}>
                                {formatearFecha(sesion.fecha)} {sesion.hora_inicio.slice(0, 5)} · {sesion.sala_nombre} ({cuposLibres(sesion)} libres)
                              </option>
                            ))}
                          </select>
                        </div>
                      )}
                    </td>
                    <td>
                      <button
                        className="boton boton-secundario"
                        type="button"
                        disabled={!seleccion[articulo.id] || enviando === articulo.id}
                        onClick={() => handleAsignar(articulo)}
                      >
                        {enviando === articulo.id ? "Asignando..." : "Asignar"}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}