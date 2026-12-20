import { useEffect, useState } from "react";
import Chart from "react-apexcharts";
import { getGraficosConferencia } from "../../../api/dashboardApi";
import "./GraficosConferencia.css";

// Mismos colores por estado que el dashboard del autor, para que se lea igual en todo el sistema
const COLORES_ESTADO = {
  postulado: "#4a2a52",
  en_revision: "#d97706",
  aceptado: "#15803d",
  rechazado: "#b6aab8",
  correccion_avalada: "#0e7490",
  correccion_no_avalada: "#b91c1c",
  aprobado_publicacion: "#166534",
};
const COLORES_EXTRA = ["#2563eb", "#0d9488", "#9333ea", "#be123c"]; // Por si se agregan estados nuevos
const COLOR_PRINCIPAL = "#4a2a52";
const COLOR_PENDIENTE = "#d8d2c8";

const BASE = {
  chart: { fontFamily: "inherit", toolbar: { show: false }, animations: { speed: 300 } },
  dataLabels: { enabled: false },
  grid: { borderColor: "#ece7df" },
};

// En celular las barras horizontales necesitan menos espacio para las etiquetas
const EN_CELULAR = { breakpoint: 600, options: { yaxis: { labels: { maxWidth: 110 } } } };

// Marcas enteras en el eje de cantidades: con numeros pequenos ApexCharts repetiria valores (1, 1, 2, 2...)
const ejeEntero = (maximo) => {
  const paso = Math.max(1, Math.ceil(maximo / 6)); // Como mucho 6 marcas
  const tope = Math.max(1, Math.ceil(maximo / paso)) * paso;
  return { min: 0, max: tope, tickAmount: tope / paso, labels: { formatter: (valor) => Math.round(valor) } };
};

const formatearDia = (fecha) =>
  new Date(`${fecha}T00:00:00`).toLocaleDateString("es-CO", { day: "numeric", month: "short" });

function Grafico({ titulo, vacio, mensajeVacio, children }) {
  return (
    <div className="dashboard-tarjeta graficos-tarjeta">
      <h2>{titulo}</h2>
      {vacio ? <p className="dashboard-texto graficos-vacio">{mensajeVacio}</p> : children}
    </div>
  );
}

// HU-73 y HU-27: los indicadores y los 4 graficos de la conferencia elegida. Se vuelven a pedir al cambiar de conferencia.
export default function GraficosConferencia({ eventoId }) {
  const [datos, setDatos] = useState(null);
  const [errorEn, setErrorEn] = useState(null); // Id de la conferencia cuya consulta fallo

  useEffect(() => {
    if (!eventoId) return;
    let vigente = true; // Evita mostrar una respuesta vieja si el usuario cambia rapido de conferencia
    getGraficosConferencia(eventoId)
      .then(({ data }) => vigente && setDatos(data))
      .catch(() => vigente && setErrorEn(eventoId));
    return () => {
      vigente = false;
    };
  }, [eventoId]);

  if (errorEn === eventoId) return <p className="mensaje-error">No se pudieron cargar los gráficos de la conferencia.</p>;
  if (!datos || String(datos.evento.id) !== String(eventoId)) return <p>Cargando gráficos...</p>;

  const totalArticulos = datos.por_estado.reduce((suma, fila) => suma + fila.total, 0);
  const lineas = [...datos.por_linea_tematica].sort((a, b) => b.total - a.total);
  const dias = datos.postulaciones_por_dia;
  const revisores = datos.evaluaciones_por_revisor;
  const altoBarras = (cantidad) => Math.max(220, cantidad * 48 + 80);
  const maximoLinea = Math.max(0, ...lineas.map((fila) => fila.total));
  const maximoRevisor = Math.max(0, ...revisores.map((r) => r.completadas + r.pendientes));
  const maximoDia = Math.max(0, ...dias.map((dia) => dia.total));

  // HU-27: indicadores principales. Aceptados incluye los que ya siguieron a la correccion o fueron aprobados.
  const contar = (...estados) =>
    datos.por_estado.filter((fila) => estados.includes(fila.estado)).reduce((suma, fila) => suma + fila.total, 0);
  const completadas = revisores.reduce((suma, r) => suma + r.completadas, 0);
  const asignadas = revisores.reduce((suma, r) => suma + r.completadas + r.pendientes, 0);
  const indicadores = [
    { texto: "Artículos postulados", valor: totalArticulos },
    { texto: "En revisión", valor: contar("en_revision") },
    { texto: "Aceptados", valor: contar("aceptado", "correccion_avalada", "correccion_no_avalada", "aprobado_publicacion") },
    { texto: "Rechazados", valor: contar("rechazado") },
    { texto: "Evaluaciones completadas", valor: asignadas ? `${Math.round((completadas * 100) / asignadas)}%` : "Sin asignar" },
  ];

  return (
    <div className="graficos-conferencia">
      <div className="dashboard-tarjetas graficos-indicadores">
        {indicadores.map((indicador) => (
          <div key={indicador.texto} className="dashboard-tarjeta">
            <span className="dashboard-etiqueta">{indicador.texto}</span>
            <strong className="dashboard-numero">{indicador.valor}</strong>
          </div>
        ))}
      </div>

      <Grafico titulo="Artículos por estado" vacio={totalArticulos === 0} mensajeVacio="Esta conferencia todavía no tiene artículos.">
        <Chart
          type="donut"
          height={300}
          series={datos.por_estado.map((fila) => fila.total)}
          options={{
            ...BASE,
            labels: datos.por_estado.map((fila) => fila.texto),
            colors: datos.por_estado.map((fila, i) => COLORES_ESTADO[fila.estado] ?? COLORES_EXTRA[i % COLORES_EXTRA.length]),
            legend: { position: "bottom" },
            plotOptions: { pie: { donut: { labels: { show: true, total: { show: true, label: "Artículos" } } } } },
          }}
        />
      </Grafico>

      <Grafico titulo="Artículos por línea temática" vacio={totalArticulos === 0} mensajeVacio="Esta conferencia todavía no tiene artículos.">
        <Chart
          type="bar"
          height={altoBarras(lineas.length)}
          series={[{ name: "Artículos", data: lineas.map((fila) => fila.total) }]}
          options={{
            ...BASE,
            colors: [COLOR_PRINCIPAL],
            plotOptions: { bar: { horizontal: true, borderRadius: 4, barHeight: "60%" } },
            dataLabels: { enabled: true, style: { colors: ["#fff"] }, formatter: (valor) => (valor > 0 ? valor : "") },
            xaxis: { categories: lineas.map((fila) => fila.texto), ...ejeEntero(maximoLinea) },
            yaxis: { labels: { maxWidth: 180 } },
            tooltip: { y: { formatter: (valor) => `${valor} artículo${valor === 1 ? "" : "s"}` } },
            responsive: [EN_CELULAR],
          }}
        />
      </Grafico>

      <Grafico titulo="Postulaciones por día" vacio={dias.length === 0} mensajeVacio="Todavía no hay postulaciones en esta conferencia.">
        <Chart
          type="line"
          height={300}
          series={[{ name: "Postulaciones", data: dias.map((dia) => dia.total) }]}
          options={{
            ...BASE,
            colors: [COLOR_PRINCIPAL],
            stroke: { width: 3, curve: "straight" },
            markers: { size: dias.length > 30 ? 0 : 4 },
            xaxis: {
              categories: dias.map((dia) => formatearDia(dia.fecha)),
              tickAmount: Math.min(dias.length, 8),
              labels: { rotate: -45, hideOverlappingLabels: true },
            },
            yaxis: ejeEntero(maximoDia),
          }}
        />
      </Grafico>

      <Grafico titulo="Evaluaciones por revisor" vacio={revisores.length === 0} mensajeVacio="Todavía no hay revisores asignados en esta conferencia.">
        <Chart
          type="bar"
          height={altoBarras(revisores.length)}
          series={[
            { name: "Completadas", data: revisores.map((r) => r.completadas) },
            { name: "Pendientes", data: revisores.map((r) => r.pendientes) },
          ]}
          options={{
            ...BASE,
            chart: { ...BASE.chart, stacked: true },
            colors: [COLOR_PRINCIPAL, COLOR_PENDIENTE],
            plotOptions: { bar: { horizontal: true, borderRadius: 4, barHeight: "60%" } },
            xaxis: { categories: revisores.map((r) => r.nombre), ...ejeEntero(maximoRevisor) },
            yaxis: { labels: { maxWidth: 180 } },
            legend: { position: "bottom" },
            responsive: [EN_CELULAR],
          }}
        />
      </Grafico>
    </div>
  );
}
