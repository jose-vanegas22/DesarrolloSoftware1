import { ArrowLeft, Ban, Pencil, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { getArticulo, reemplazarPdfArticulo, descargarPdf } from "../../api/articulosApi";
import { obtenerRolActivo } from "../../api/authApi";
import QuitarCoautorModal from "./components/QuitarCoautorModal";
import DeshabilitarArticuloModal from "./components/DeshabilitarArticuloModal";
import FormularioEvaluacion from "./components/FormularioEvaluacion";
import ListaEvaluaciones from "./components/ListaEvaluaciones";
import FormularioAvalCorreccion from "./components/FormularioAvalCorreccion";
import ListaAvalesCorreccion from "./components/ListaAvalesCorreccion";
import EntregaVersiones from "./components/EntregaVersiones";
import "./ArticuloDetallePage.css";

const formatearFecha = (fecha) =>
  new Date(fecha).toLocaleString("es-CO", {
    day: "2-digit",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });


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

  // Se pide un enlace nuevo en cada clic, porque el enlace vence a los 5 minutos
  const handleAbrirPdf = async () => {
    setErrorPdf("");
    try {
      const { data } = await descargarPdf(articulo.id);
      window.open(data.url, "_blank", "noopener");
    } catch (err) {
      setErrorPdf(err.response?.data?.detail || "No se pudo abrir el PDF.");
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

      <div className="detalle-columnas">
        <div className="detalle-columna">

          {esComite ? (
            <section className="detalle-tarjeta">
              <h2>Resultado de la evaluación</h2>
              <div className="detalle-resultado">
                <span className={`detalle-etiqueta detalle-resultado-etiqueta${
                  articulo.estado === "aceptado" ? " detalle-resultado-aceptado" :
                    articulo.estado === "rechazado" ? " detalle-resultado-rechazado" : ""
                }`}>
                  {articulo.estado === "aceptado" ? "Aceptado" :
                    articulo.estado === "rechazado" ? "Rechazado" : "Resultado pendiente"}
                </span>
                <p className="detalle-texto">
                  {articulo.estado === "aceptado"
                    ? "El artículo fue aceptado con al menos dos votos a favor entre las tres evaluaciones."
                    : articulo.estado === "rechazado"
                      ? "El artículo fue rechazado con al menos dos votos en contra entre las tres evaluaciones."
                      : "El resultado se calcula automáticamente cuando se registran las tres evaluaciones."}
                </p>
              </div>
              {errorResultado && <p className="mensaje-error">{errorResultado}</p>}
              <button className="boton boton-secundario detalle-resultado-actualizar" type="button" onClick={handleActualizarResultado} disabled={actualizandoResultado}>
                {actualizandoResultado ? "Actualizando..." : "Actualizar resultado"}
              </button>
            </section>
          ) : (
            <div className="detalle-tarjeta">
              <h2>Estado del artículo</h2>
              <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginTop: "0.5rem" }}>
                <span className="detalle-etiqueta" style={{ fontSize: "1rem", padding: "0.4rem 0.8rem" }}>
                  {articulo.estado_nombre || "Estado no disponible"}
                </span>
              </div>
              <p className="detalle-texto" style={{ marginTop: "0.75rem", fontSize: "0.9rem", color: "#555" }}>
                Etapa actual en la que se encuentra tu postulación.
              </p>
            </div>
          )}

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
          </div>

          <div className="detalle-tarjeta">
            <h2>Autores</h2>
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

          <ListaEvaluaciones
            key={articulo.evaluacion?.revision ? "evaluado" : "pendiente"}
            articuloId={articulo.id}
          />

          {/* Solo cuando el autor ya entrego una version corregida; el key la vuelve a cargar tras un aval */}
          {articulo.version_corregida_vigente && (
            <ListaAvalesCorreccion
              key={recargarAvalesKey}
              articuloId={articulo.id}
              estadoArticulo={articulo.estado}
              esComite={esComite}
            />
          )}
        </div>

        <div className="detalle-tarjeta">
          <h2>Artículo en PDF</h2>
          {articulo.fecha_pdf ? (
            <p className="detalle-texto">Entregado el {formatearFecha(articulo.fecha_pdf)}</p>
          ) : (
            <p className="detalle-texto">Todavía no se ha entregado el PDF.</p>
          )}

          {articulo.fecha_pdf && (
            <button className="boton boton-secundario" type="button" onClick={handleAbrirPdf}>
              Abrir PDF del artículo
            </button>
          )}
          {errorPdf && <p className="mensaje-error">{errorPdf}</p>}

          {esAutor && articulo.postulacion_abierta ? (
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
          ) : (
            <p className="detalle-texto detalle-aviso">
              El plazo para reemplazar el PDF ya terminó.
            </p>
          )}
        </div>
      </div>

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

      {esComite && (
        <>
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

          {articulo.version_corregida_vigente && (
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
        </>
      )}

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