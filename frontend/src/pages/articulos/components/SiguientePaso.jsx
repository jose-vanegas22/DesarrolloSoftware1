// Titulo y explicacion de lo que sigue segun el estado del articulo y quien lo mira
const describir = (articulo, esAutor) => {
  switch (articulo.estado) {
    case "postulado":
      return esAutor
        ? ["Tu artículo está postulado", "Puedes editarlo y reemplazar el PDF hasta que cierre la postulación."]
        : ["Esperando el cierre de la postulación", "Después se asignan los tres revisores."];
    case "en_revision":
      return esAutor
        ? ["Tu artículo está en revisión", "Los revisores lo están evaluando. Te avisaremos por correo cuando haya una decisión."]
        : ["En revisión", "El resultado se calcula cuando se registran las tres evaluaciones."];
    case "rechazado":
      return [
        "El artículo no fue aceptado",
        esAutor ? "Revisa los comentarios de las evaluaciones." : "Recibió dos o más votos en contra.",
      ];
    case "aceptado":
      if (articulo.version_corregida_vigente) {
        return [
          esAutor ? "Los revisores están avalando tu corrección" : "Pendiente el aval de la corrección",
          "Se necesitan dos avales para continuar.",
        ];
      }
      return esAutor
        ? ["Entrega la versión corregida", "Tu artículo fue aceptado. Sube la versión corregida antes de la fecha límite."]
        : ["Esperando la versión corregida", "El autor debe entregarla antes de la fecha límite."];
    case "correccion_no_avalada":
      return [
        "La corrección no fue avalada",
        esAutor ? "Puedes entregar una nueva versión corregida antes de la fecha límite." : "Dos revisores no avalaron la corrección.",
      ];
    case "correccion_avalada":
      if (articulo.tiene_version_final) {
        return [
          esAutor ? "El comité revisa tu versión final" : "Pendiente la aprobación de la versión final",
          "Ya se entregaron la versión final y la cesión de derechos.",
        ];
      }
      // HU-63: el comite rechazo la ultima version final; el autor ve el comentario y puede entregarla de nuevo
      if (articulo.decision_final?.decision === "rechazar") {
        return [
          "La versión final fue rechazada",
          `Comentario del comité: ${articulo.decision_final.comentario}` +
            (esAutor ? " Corrige y entrega de nuevo la versión final antes de la fecha límite." : ""),
        ];
      }
      return esAutor
        ? ["Entrega la versión final", "La corrección fue avalada. Sube la versión final y la cesión de derechos firmada."]
        : ["Esperando la versión final", "El autor debe entregar la versión final y la cesión de derechos."];
    case "aprobado_publicacion":
      return [
        "Aprobado para publicación",
        articulo.decision_final?.comentario
          ? `Comentario del comité: ${articulo.decision_final.comentario}`
          : "El proceso del artículo terminó.",
      ];
    default:
      return [articulo.estado_nombre, ""];
  }
};

// Tarjeta resaltada con lo que sigue en el proceso. children permite agregar un boton de accion.
export default function SiguientePaso({ articulo, esAutor, children }) {
  const [titulo, texto] = describir(articulo, esAutor);

  return (
    <section className="detalle-tarjeta detalle-siguiente">
      <h2>Siguiente paso</h2>
      <strong>{titulo}</strong>
      {texto && <p className="detalle-texto">{texto}</p>}
      {children}
    </section>
  );
}
