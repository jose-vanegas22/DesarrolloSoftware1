import { Pencil } from "lucide-react";
import { Link } from "react-router";

const MESES = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
const DIA_MS = 24 * 60 * 60 * 1000;

const partes = (fecha) => {
  const [anio, mes, dia] = fecha.split("-").map(Number);
  return { anio, mes, dia };
};

// Texto del talon del boleto: si la conferencia cruza de mes o de año, se muestran los dos
const talon = (conferencia) => {
  const inicio = partes(conferencia.fecha_inicio);
  const fin = partes(conferencia.fecha_fin);
  const mismoMes = inicio.mes === fin.mes && inicio.anio === fin.anio;
  return {
    mes: mismoMes ? MESES[inicio.mes - 1] : `${MESES[inicio.mes - 1]} – ${MESES[fin.mes - 1]}`,
    dias: mismoMes && inicio.dia === fin.dia ? `${inicio.dia}` : `${inicio.dia} – ${fin.dia}`,
    anio: inicio.anio === fin.anio ? `${inicio.anio}` : `${inicio.anio} – ${fin.anio}`,
  };
};

// Cuando es la conferencia respecto a hoy
const cuando = (conferencia) => {
  const hoy = new Date();
  hoy.setHours(0, 0, 0, 0);
  const inicio = new Date(`${conferencia.fecha_inicio}T00:00:00`);
  const fin = new Date(`${conferencia.fecha_fin}T00:00:00`);
  if (hoy > fin) return { texto: "Finalizada", estado: "fin" };
  if (hoy >= inicio) return { texto: "En curso", estado: "curso" };
  const dias = Math.round((inicio - hoy) / DIA_MS);
  return { texto: dias === 1 ? "Empieza mañana" : `Empieza en ${dias} días`, estado: "proxima" };
};

// Cada conferencia se muestra como un boleto de evento
export default function ConferenciasTabla({ conferencias, onEditar, onFechas, esAutor }) {
  return (
    <div className="conferencias-boletos">
      {conferencias.map((conferencia) => {
        const fechas = talon(conferencia);
        const momento = cuando(conferencia);
        return (
          <article
            key={conferencia.id}
            className={momento.estado === "fin" ? "conferencia-boleto conferencia-finalizada" : "conferencia-boleto"}
          >
            <div className="conferencia-talon">
              <span>{fechas.mes}</span>
              <strong>{fechas.dias}</strong>
              <span>{fechas.anio}</span>
            </div>

            <div className="conferencia-cuerpo">
              <div>
                <h2>{conferencia.nombre}</h2>
                <span className={`conferencia-cuando conferencia-${momento.estado}`}>{momento.texto}</span>
              </div>

              <div className="conferencia-etiquetas">
                {!conferencia.activo && <span className="conferencia-etiqueta">Inactiva</span>}
                <span className={conferencia.postulacion_abierta ? "conferencia-etiqueta conferencia-abierta" : "conferencia-etiqueta"}>
                  {conferencia.postulacion_abierta ? "Postulación abierta" : "Postulación cerrada"}
                </span>
                <span className={conferencia.agenda_publicada ? "conferencia-etiqueta conferencia-publicada" : "conferencia-etiqueta"}>
                  {conferencia.agenda_publicada ? "Agenda publicada" : "Agenda sin publicar"}
                </span>
              </div>

              {esAutor && (conferencia.postulacion_abierta || conferencia.agenda_publicada) && (
                <div className="conferencias-botones">
                  {conferencia.postulacion_abierta && (
                    <Link
                      className="boton boton-secundario"
                      aria-label={`Postular artículo a ${conferencia.nombre}`}
                      to={`/articulos/postular?evento=${conferencia.id}`}
                    >
                      Postular artículo
                    </Link>
                  )}
                  {conferencia.agenda_publicada && (
                    <Link
                      className="boton boton-principal"
                      aria-label={`Ver la agenda de ${conferencia.nombre}`}
                      to={`/conferencias/${conferencia.id}/agenda`}
                    >
                      Ver agenda
                    </Link>
                  )}
                </div>
              )}

              {onEditar && (
                <div className="conferencias-botones">
                  <button
                    className="conferencias-accion"
                    type="button"
                    aria-label={`Editar ${conferencia.nombre}`}
                    onClick={() => onEditar(conferencia)}
                  >
                    <Pencil size={16} aria-hidden="true" />
                  </button>
                  <button
                    className="boton boton-secundario"
                    type="button"
                    aria-label={`Fechas límite de ${conferencia.nombre}`}
                    onClick={() => onFechas(conferencia)}
                  >
                    Fechas límite
                  </button>
                  <Link
                    className="boton boton-secundario"
                    aria-label={`Sesiones de ${conferencia.nombre}`}
                    to={`/conferencias/${conferencia.id}/sesiones`}
                  >
                    Sesiones
                  </Link>
                  <Link
                    className="boton boton-principal"
                    aria-label={`Ver la agenda de ${conferencia.nombre}`}
                    to={`/conferencias/${conferencia.id}/agenda`}
                  >
                    Agenda
                  </Link>
                </div>
              )}
            </div>
          </article>
        );
      })}
    </div>
  );
}