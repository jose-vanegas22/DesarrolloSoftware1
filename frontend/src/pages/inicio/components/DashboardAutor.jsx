import { useEffect, useState } from "react";
import Chart from "react-apexcharts";
import { Link } from "react-router";
import { getResumenAutor } from "../../../api/dashboardApi";
import { getPerfil } from "../../../api/usuariosApi";
import "./DashboardAutor.css";

// Texto y colores de cada estado; los usan las tarjetas y el grafico para que coincidan.
// color = el del grafico; colorTexto = uno mas oscuro para que el numero se lea bien sobre el fondo.
const ESTADOS = [
  { valor: "postulado", texto: "Postulados", color: "#4a2a52", colorTexto: "#4a2a52" },
  { valor: "en_revision", texto: "En revisión", color: "#d97706", colorTexto: "#9a4f00" },
  { valor: "aceptado", texto: "Aceptados", color: "#15803d", colorTexto: "#15803d" },
  { valor: "rechazado", texto: "Rechazados", color: "#b6aab8", colorTexto: "#6b5f6e" },
  { valor: "correccion_avalada", texto: "Corrección avalada", color: "#0e7490", colorTexto: "#0e7490" },
  { valor: "correccion_no_avalada", texto: "Corrección no avalada", color: "#b91c1c", colorTexto: "#b91c1c" },
  { valor: "aprobado_publicacion", texto: "Aprobados para publicación", color: "#166534", colorTexto: "#166534" },
];

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleString("es-CO", {
    day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit",
  });

export default function DashboardAutor() {
  const [resumen, setResumen] = useState(null);
  const [nombre, setNombre] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([getResumenAutor(), getPerfil()])
      .then(([respuestaResumen, respuestaPerfil]) => {
        setResumen(respuestaResumen.data);
        setNombre(respuestaPerfil.data.nombres);
      })
      .catch(() => setError("No se pudo cargar el resumen de tus artículos."));
  }, []);

  if (error) return <p className="mensaje-error">{error}</p>;
  if (!resumen) return <p>Cargando resumen...</p>;

  const total = ESTADOS.reduce((suma, estado) => suma + resumen.totales[estado.valor], 0);
  const opcionesGrafico = {
    chart: { fontFamily: "inherit" },
    labels: ESTADOS.map((estado) => estado.texto),
    colors: ESTADOS.map((estado) => estado.color),
    legend: { position: "bottom" },
    dataLabels: { enabled: false },
    plotOptions: { pie: { donut: { labels: { show: true, total: { show: true, label: "Artículos" } } } } },
  };

  return (
    <section className="dashboard-autor">
      <header>
        <h1>Hola, {nombre}</h1>
        <p className="dashboard-texto">Este es el resumen de tus artículos y lo que tienes pendiente.</p>
      </header>

      <div className="dashboard-tarjetas">
        {ESTADOS.map((estado) => (
          <div key={estado.valor} className="dashboard-tarjeta">
            <span className="dashboard-etiqueta">{estado.texto}</span>
            <strong className="dashboard-numero" style={{ color: estado.colorTexto }}>
              {resumen.totales[estado.valor]}
            </strong>
          </div>
        ))}
      </div>

      <div className="dashboard-fila">
        <div className="dashboard-tarjeta dashboard-grafico">
          <h2>Mis artículos por estado</h2>
          {total > 0 ? (
            <Chart
              type="donut"
              series={ESTADOS.map((estado) => resumen.totales[estado.valor])}
              options={opcionesGrafico}
              height={280}
            />
          ) : (
            <p className="dashboard-texto">Todavía no tienes artículos.</p>
          )}
        </div>

        <div className="dashboard-tarjeta dashboard-pendientes">
          <h2>Acciones pendientes</h2>
          {resumen.pendientes.length === 0 && <p className="dashboard-texto">No tienes acciones pendientes.</p>}
          <ul className="dashboard-lista">
            {resumen.pendientes.map((pendiente) => (
              <li key={`${pendiente.articulo}-${pendiente.accion}`}>
                <div>
                  <strong>{pendiente.accion}</strong>
                  <span className="dashboard-texto">{pendiente.titulo}</span>
                </div>
                <span className="dashboard-fecha">
                  {pendiente.fecha_limite ? `Vence el ${formatearFecha(pendiente.fecha_limite)}` : "Sin fecha límite"}
                </span>
                <Link className="boton boton-secundario" to={`/articulos/${pendiente.articulo}`}>
                  Ir al artículo
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="dashboard-tarjeta">
        <h2>Próximas fechas límite</h2>
        {resumen.proximas_fechas.length === 0 ? (
          <p className="dashboard-texto">No hay fechas límite próximas.</p>
        ) : (
          <div className="dashboard-tabla">
            <table>
              <thead>
                <tr>
                  <th>Fecha</th>
                  <th>Etapa</th>
                  <th>Conferencia</th>
                </tr>
              </thead>
              <tbody>
                {resumen.proximas_fechas.map((fecha, indice) => (
                  <tr key={indice}>
                    <td><strong>{formatearFecha(fecha.fecha)}</strong></td>
                    <td>{fecha.etapa}</td>
                    <td>{fecha.conferencia}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}