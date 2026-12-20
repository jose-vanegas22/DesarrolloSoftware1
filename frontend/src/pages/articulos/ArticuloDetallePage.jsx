import { ArrowLeft, Ban, Pencil, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { getArticulo, reemplazarPdfArticulo } from "../../api/articulosApi";
import { obtenerRolActivo } from "../../api/authApi";
import QuitarCoautorModal from "./components/QuitarCoautorModal";
import DeshabilitarArticuloModal from "./components/DeshabilitarArticuloModal";
import FormularioEvaluacion from "./components/FormularioEvaluacion";
import ListaEvaluaciones from "./components/ListaEvaluaciones";
import FormularioAvalCorreccion from "./components/FormularioAvalCorreccion";
import ListaAvalesCorreccion from "./components/ListaAvalesCorreccion";
import EntregaVersiones from "./components/EntregaVersiones";
import LineaTiempoArticulo from "./components/LineaTiempoArticulo";
import SiguientePaso from "./components/SiguientePaso";
import DocumentosArticulo from "./components/DocumentosArticulo";
import FormularioDecisionFinal from "./components/FormularioDecisionFinal";
import HistorialEvaluaciones from "./components/HistorialEvaluaciones";
import RespuestaAsignacion from "./components/RespuestaAsignacion";
import "./ArticuloDetallePage.css";

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleString("es-CO", {
    day: "2-digit",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

// Estados en los que el comite todavia puede registrar la evaluacion inicial
const ESTADOS_EVALUACION = ["postulado", "en_revision"];

export default function ArticuloDetallePage() {
  const { id } = useParams();
  const [articulo, setArticulo] = useState(null);
  const [error, setError] = useState("");
  const [coautorQuitado, setCoautorQuitado] = useState(null);
  const { state } = useLocation(); // Recibe el mensaje que deja la pantalla de edicion al guardar
  const [mensaje, setMensaje] = useState(state?.mensaje ?? "");
  const esAutor = obtenerRolActivo() === "autor";
  const esGestor = ["administrador", "comite"].includes(obtenerRolActivo());
  const [confirmandoDeshabilitar, setConfirmandoDeshabilitar] = useState(false);
  const navigate = useNavigate();
  const esComite = obtenerRolActivo() === "comite";
  const [actualizandoResultado, setActualizandoResultado] = useState(false);
  const [errorResultado, setErrorResultado] = useState("");
  const [nuevoArchivo, setNuevoArchivo] = useState(null);
  const [cargandoPdf, setCargandoPdf] = useState(false);
  const [errorPdf, setErrorPdf] = useState("");
  const [recargarAvalesKey, setRecargarAvalesKey] = useState(0);
  const [pestana, setPestana] = useState("evaluaciones"); // Evaluaciones o avales de la correccion
  const inputArchivoRef = useRef(null);

  const recargarArticulo = async () => {
    try {
      const { data } = await getArticulo(id);
      setArticulo(data);
    } catch {
      // Mantiene el estado actual si falla la recarga silenciosa
    }
  };

  useEffect(() => {
    getArticulo(id)
      .then(({ data }) => setArticulo(data))
      .catch((err) =>
        setError(
          err.response?.status === 404
            ? "No se encontró el artículo o no tienes permiso para verlo."
            : "No se pudo cargar el artículo."
        )
      );
  }, [id]);

  // Vuelve a consultar el articulo para ver si otro revisor completo las evaluaciones
  const handleActualizarResultado = async () => {
    setActualizandoResultado(true);
    setErrorResultado("");
    try {
      const { data } = await getArticulo(id);
      setArticulo(data);
      setRecargarAvalesKey((k) => k + 1);
    } catch {
      setErrorResultado("No se pudo actualizar el resultado. Intenta de nuevo.");
    } finally {
      setActualizandoResultado(false);
    }
  };

  const handleCambioArchivo = (event) => {
    const file = event.target.files?.[0];
    setErrorPdf("");

    if (!file) {
      setNuevoArchivo(null);
      return;
    }

    if (file.type !== "application/pdf") {
      setErrorPdf("El archivo debe ser un PDF.");
      setNuevoArchivo(null);
      return;
    }

    setNuevoArchivo(file);
  };

  const handleReemplazarPdf = async (event) => {
    event.preventDefault();
    if (!nuevoArchivo) return;

    setCargandoPdf(true);
    setErrorPdf("");

    const formData = new FormData();
    formData.append("archivo", nuevoArchivo);

    try {
      await reemplazarPdfArticulo(articulo.id, formData);
      setMensaje("El PDF fue reemplazado correctamente.");
      setNuevoArchivo(null);
      if (inputArchivoRef.current) inputArchivoRef.current.value = "";
      setArticulo((prev) => ({
        ...prev,
        fecha_pdf: new Date().toISOString(),
      }));
    } catch (err) {
      const status = err.response?.status;
      setErrorPdf(
        status === 403
          ? "No tienes permiso para reemplazar el PDF de este artículo."
          : status === 413
            ? "El archivo es demasiado grande."
            : "No se pudo reemplazar el PDF. Intenta de nuevo."
      );
    } finally {
      setCargandoPdf(false);
    }
  };

  const handleQuitado = () => {
    const idQuitado = coautorQuitado.id;
    setArticulo((prev) => ({
      ...prev,
      autores: prev.autores.filter((autor) => autor.id !== idQuitado),
    }));
    setMensaje("Coautor quitado correctamente.");
    setCoautorQuitado(null);
  };

  const volver = (
    <Link className="detalle-volver" to="/articulos" aria-label="Volver a artículos">
      <ArrowLeft size={18} aria-hidden="true" />
    </Link>
  );

  if (!articulo) {
    return (
      <section className="detalle-pagina">
        <div className="detalle-encabezado">
          {volver}
          <h1>Detalle del artículo</h1>
        </div>
        {error ? <p className="mensaje-error">{error}</p> : <p>Cargando artículo...</p>}
      </section>
    );
  }

  const hayAvales = Boolean(articulo.version_corregida_vigente);
  const verAvales = pestana === "avales" && hayAvales;
  const verHistorial = pestana === "historial";

  return (
    <section className="detalle-pagina">
      <div className="detalle-encabezado">
        {volver}
        <div>
          <h1>{articulo.titulo}</h1>
          <span className="detalle-etiqueta">{articulo.estado_nombre}</span>
        </div>
        {esAutor && articulo.postulacion_abierta && (
          <Link className="boton boton-secundario detalle-editar" to={`/articulos/${articulo.id}/editar`}>
            <Pencil size={16} aria-hidden="true" />
            Editar
          </Link>
        )}
        {esGestor && (
          <button className="boton boton-secundario detalle-editar" type="button" onClick={() => setConfirmandoDeshabilitar(true)}>
            <Ban size={16} aria-hidden="true" />
            Deshabilitar
          </button>
        )}
      </div>

      {mensaje && <p className="mensaje-exito">{mensaje}</p>}

      <LineaTiempoArticulo articulo={articulo} />

      <div className="detalle-columnas">
        <div className="detalle-columna">
          <div className="detalle-tarjeta">
            <h2>Información</h2>
            <dl className="detalle-datos">
              <div>
                <dt>Conferencia</dt>
                <dd>{articulo.evento_nombre}</dd>
              </div>
              <div>
                <dt>Línea temática</dt>
                <dd>{articulo.linea_tematica_nombre}</dd>
              </div>
              <div>
                <dt>Fecha de postulación</dt>
                <dd>{formatearFecha(articulo.creado)}</dd>
              </div>
            </dl>
            <h3>Resumen</h3>
            <p className="detalle-texto">{articulo.resumen}</p>
            <h3>Palabras clave</h3>
            <p className="detalle-texto">{articulo.palabras_clave}</p>

            <h3>Autores</h3>
            <ul className="detalle-autores">
              {articulo.autores.map((autor, indice) => (
                <li key={autor.id}>
                  <div>
                    <strong>{autor.nombre}</strong>
                    {indice === 0 && <span className="detalle-etiqueta">Responsable</span>}
                    <p>{autor.afiliacion}</p>
                    <p>{autor.correo}</p>
                  </div>
                  {esAutor && articulo.postulacion_abierta && indice > 0 && (
                    <button
                      className="detalle-quitar"
                      type="button"
                      aria-label={`Quitar a ${autor.nombre}`}
                      title="Quitar coautor"
                      onClick={() => {
                        setMensaje("");
                        setCoautorQuitado(autor);
                      }}
                    >
                      <X size={16} aria-hidden="true" />
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </div>

          {/* Evaluaciones, avales e historial se ven en pestañas, una a la vez */}
          <section className="detalle-tarjeta detalle-pestanas">
            <div className="detalle-pestanas-lista" role="tablist" aria-label="Revisión del artículo">
              <button type="button" role="tab" aria-selected={!verAvales && !verHistorial} onClick={() => setPestana("evaluaciones")}>
                Evaluaciones
              </button>
              {hayAvales && (
                <button type="button" role="tab" aria-selected={verAvales} onClick={() => setPestana("avales")}>
                  Avales de la corrección
                </button>
              )}
              <button type="button" role="tab" aria-selected={verHistorial} onClick={() => setPestana("historial")}>
                Historial
              </button>
            </div>
            {verHistorial ? (
              // HU-64. El key cambia con cada voto o decision, asi el historial se vuelve a cargar
              <HistorialEvaluaciones
                key={`${articulo.estado}-${recargarAvalesKey}-${Boolean(articulo.evaluacion?.revision)}`}
                articuloId={articulo.id}
              />
            ) : verAvales ? (
              <ListaAvalesCorreccion
                key={recargarAvalesKey}
                articuloId={articulo.id}
                estadoArticulo={articulo.estado}
                esComite={esComite}
              />
            ) : (
              <ListaEvaluaciones
                key={articulo.evaluacion?.revision ? "evaluado" : "pendiente"}
                articuloId={articulo.id}
              />
            )}
          </section>
        </div>

        <aside className="detalle-columna">
          <SiguientePaso articulo={articulo} esAutor={esAutor}>
            {esComite && (
              <>
                {errorResultado && <p className="mensaje-error">{errorResultado}</p>}
                <button className="boton boton-secundario" type="button" onClick={handleActualizarResultado} disabled={actualizandoResultado}>
                  {actualizandoResultado ? "Actualizando..." : "Actualizar estado"}
                </button>
              </>
            )}
          </SiguientePaso>

          {/* HU-20 y HU-21. El key cambia con cada entrega, asi el formulario vuelve a quedar vacio */}
          {esAutor && (
            <EntregaVersiones
              key={`${articulo.version_corregida_vigente}-${articulo.tiene_version_final}`}
              articulo={articulo}
              onEntregado={(texto) => {
                setMensaje(texto);
                recargarArticulo();
              }}
            />
          )}

          {/* HU-74: el revisor responde su asignacion; hasta aceptarla no ve el formulario de evaluacion */}
          {esComite && articulo.mi_asignacion && articulo.mi_asignacion.estado !== "aceptada" && (
            <RespuestaAsignacion
              articuloId={articulo.id}
              asignacion={articulo.mi_asignacion}
              onRespondida={(texto) => {
                setMensaje(texto);
                recargarArticulo();
              }}
            />
          )}

          {esComite && ESTADOS_EVALUACION.includes(articulo.estado) &&
            (!articulo.mi_asignacion || articulo.mi_asignacion.estado === "aceptada") && (
            <FormularioEvaluacion
              key={articulo.id}
              articuloId={articulo.id}
              evaluacion={articulo.evaluacion}
              onEvaluado={() => {
                setMensaje("Evaluación registrada correctamente.");
                getArticulo(id)
                  .then(({ data }) => setArticulo(data))
                  .catch(() => setMensaje("Evaluación registrada. Recarga la página para actualizar el estado del artículo."));
              }}
            />
          )}

          {/* HU-62: solo los revisores asignados avalan. Ya evaluaron el articulo, porque sin las tres
              evaluaciones no hay aceptacion ni version corregida */}
          {esComite && hayAvales && articulo.evaluacion?.revision && (
            <FormularioAvalCorreccion
              key={`aval-${articulo.id}-${articulo.version_corregida_vigente}`}
              articuloId={articulo.id}
              versionId={articulo.version_corregida_vigente}
              estadoArticulo={articulo.estado}
              onAvalRegistrado={() => {
                setMensaje("Aval de versión corregida registrado correctamente.");
                setRecargarAvalesKey((k) => k + 1);
                recargarArticulo();
              }}
            />
          )}

          {/* HU-63: el comite decide cuando ya estan la version final y la cesion, y aun no hay decision */}
          {esComite && articulo.estado === "correccion_avalada" && articulo.tiene_version_final && !articulo.decision_final && (
            <FormularioDecisionFinal
              articuloId={articulo.id}
              onDecidido={(texto) => {
                setMensaje(texto);
                recargarArticulo();
              }}
            />
          )}

          {/* HU-22. El key cambia con cada entrega o reemplazo, asi la lista se vuelve a cargar */}
          <DocumentosArticulo
            key={`${articulo.fecha_pdf}-${articulo.version_corregida_vigente}-${articulo.tiene_version_final}`}
            articuloId={articulo.id}
          >
            {esAutor && articulo.postulacion_abierta && (
              <form className="detalle-reemplazo" onSubmit={handleReemplazarPdf}>
                <h3>Reemplazar archivo PDF</h3>
                <div className="campo">
                  <label htmlFor="detalle-pdf">Nuevo archivo PDF (máximo 10 MB)</label>
                  <input
                    id="detalle-pdf"
                    ref={inputArchivoRef}
                    type="file"
                    accept="application/pdf,.pdf"
                    onChange={handleCambioArchivo}
                  />
                </div>
                {errorPdf && <p className="mensaje-error">{errorPdf}</p>}
                <button className="boton boton-principal" type="submit" disabled={!nuevoArchivo || cargandoPdf}>
                  {cargandoPdf ? "Subiendo..." : "Subir nuevo PDF"}
                </button>
              </form>
            )}
          </DocumentosArticulo>
        </aside>
      </div>

      {coautorQuitado && (
        <QuitarCoautorModal
          articuloId={articulo.id}
          coautor={coautorQuitado}
          onCerrar={() => setCoautorQuitado(null)}
          onQuitado={handleQuitado}
        />
      )}
      {confirmandoDeshabilitar && (
        <DeshabilitarArticuloModal
          articulo={articulo}
          onCerrar={() => setConfirmandoDeshabilitar(false)}
          onDeshabilitado={() => navigate("/articulos", { replace: true })}
        />
      )}
    </section>
  );
}
