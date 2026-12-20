import { ArrowLeft } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import { asignarRevisores, getArticulo, getRevisores } from "../../api/articulosApi";
import { getUsuarios } from "../../api/usuariosApi";
import "./ArticuloDetallePage.css";
import "./AsignarRevisoresPage.css";

const TOTAL_REVISORES = 3;

const obtenerMensajeError = (err) => {
    const estado = err.response?.status;
    const datos = err.response?.data;

    if (!err.response) return "No hay conexión con el servidor. Intenta de nuevo.";
    if (estado === 403) return "No tienes permiso para asignar revisores.";
    if (estado === 404) return "No se encontró el artículo.";
    if (typeof datos === "string") return "No se pudieron asignar los revisores.";
    if (datos?.detail) return datos.detail;


    const mensajes = Object.values(datos || {}).flat().filter((mensaje) => typeof mensaje === "string");
    return mensajes.length > 0 ? mensajes.join(" ") : "No se pudieron asignar los revisores.";
};

export default function AsignarRevisoresPage() {
    const { id } = useParams();
    const [articulo, setArticulo] = useState(null);
    const [comite, setComite] = useState([]);
    const [seleccionados, setSeleccionados] = useState([]);
    const [asignaciones, setAsignaciones] = useState([]); // HU-74: respuesta de cada revisor
    const [error, setError] = useState("");
    const [mensaje, setMensaje] = useState("");
    const [guardando, setGuardando] = useState(false);

    useEffect(() => {

        Promise.all([getArticulo(id), getUsuarios({ rol: "comite" })])
            .then(([respuestaArticulo, respuestaComite]) => {
                setArticulo(respuestaArticulo.data);
                setComite(respuestaComite.data);
            })
            .catch(() => setError("No se pudo cargar la información del artículo."));


        getRevisores(id)
            .then(({ data }) => {
                setAsignaciones(data);
                // Quien rechazo deja su lugar libre para elegir a otro revisor
                setSeleccionados(data.filter((a) => a.estado !== "rechazada").map((a) => a.revisor));
            })
            .catch((err) => {
                if (err.response?.status === 403) setError(err.response.data.detail);
            });
    }, [id]);

    const rechazaron = asignaciones.filter((a) => a.estado === "rechazada").map((a) => a.revisor);

    const handleMarcar = (usuarioId) => {
        setMensaje("");
        if (seleccionados.includes(usuarioId)) {
            setSeleccionados(seleccionados.filter((actual) => actual !== usuarioId));
        } else if (seleccionados.length < TOTAL_REVISORES) {
            setSeleccionados([...seleccionados, usuarioId]);
        }
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        setError("");
        setMensaje("");
        setGuardando(true);
        try {
            const { data } = await asignarRevisores(id, seleccionados);
            setAsignaciones(data);
            setMensaje("Revisores asignados correctamente.");
        } catch (err) {
            setError(obtenerMensajeError(err));
        } finally {
            setGuardando(false);
        }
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
                    <h1>Asignar revisores</h1>
                </div>
                {error ? <p className="mensaje-error">{error}</p> : <p>Cargando...</p>}
            </section>
        );
    }

    // Un autor o coautor no puede revisar su propio articulo
    const correosAutores = articulo.autores.map((autor) => autor.correo.toLowerCase());
    // Especialista = tiene la linea tematica del articulo entre sus especialidades
    const esEspecialista = (usuario) => (usuario.especialidades ?? []).includes(articulo.linea_tematica);
    const candidatos = comite
        .filter((usuario) => !correosAutores.includes(usuario.correo.toLowerCase()))
        .sort((a, b) => esEspecialista(b) - esEspecialista(a)); // Los especialistas primero

    return (
        <section className="detalle-pagina">
            <div className="detalle-encabezado">
                {volver}
                <div>
                    <h1>Asignar revisores</h1>
                    <span className="detalle-etiqueta">{articulo.linea_tematica_nombre}</span>
                </div>
            </div>

            {error && <p className="mensaje-error">{error}</p>}
            {mensaje && <p className="mensaje-exito">{mensaje}</p>}
            {articulo.postulacion_abierta && (
                <p className="mensaje-error">
                    La postulación de esta conferencia sigue abierta. Podrás asignar revisores cuando termine.
                </p>
            )}

            {/* HU-74: el comite ve quien acepto, rechazo o no ha respondido */}
            {asignaciones.length > 0 && (
                <div className="detalle-tarjeta">
                    <h2>Respuesta de los revisores</h2>
                    <ul className="detalle-autores">
                        {asignaciones.map((asignacion) => (
                            <li key={asignacion.id}>
                                <div>
                                    <strong>{asignacion.revisor_nombre} {asignacion.revisor_apellidos}</strong>
                                    <span className="detalle-etiqueta">{asignacion.estado_nombre}</span>
                                    {asignacion.motivo_rechazo && <p className="detalle-texto">Motivo: {asignacion.motivo_rechazo}</p>}
                                </div>
                            </li>
                        ))}
                    </ul>
                    {rechazaron.length > 0 && (
                        <p className="detalle-texto">Elige otro miembro del comité para reemplazar a quien rechazó y guarda de nuevo.</p>
                    )}
                </div>
            )}

            <form className="detalle-tarjeta" onSubmit={handleSubmit}>

                <h2>{articulo.titulo}</h2>
                <p className="detalle-texto">
                    Selecciona {TOTAL_REVISORES} miembros del comité. Llevas {seleccionados.length} de {TOTAL_REVISORES}.
                </p>

                {candidatos.length === 0 ? (
                    <p className="detalle-texto">No hay miembros del comité disponibles.</p>
                ) : (
                    <ul className="revisores-lista">
                        {candidatos.map((usuario) => {
                            const marcado = seleccionados.includes(usuario.id);
                            return (
                                <li key={usuario.id}>
                                    <label>
                                        <input
                                            type="checkbox"
                                            checked={marcado}
                                            disabled={rechazaron.includes(usuario.id) || (!marcado && seleccionados.length >= TOTAL_REVISORES)}

                                            onChange={() => handleMarcar(usuario.id)}
                                        />
                                        <span>
                                            <strong>{usuario.nombres} {usuario.apellidos}</strong>
                                            <small>{usuario.correo}</small>
                                            {rechazaron.includes(usuario.id) && <small>Rechazó esta revisión</small>}
                                            {esEspecialista(usuario) ? (
                                                <span className="detalle-etiqueta">Especialista</span>
                                            ) : (
                                                <small>Sin especialidad en esta línea</small>
                                            )}

                                        </span>
                                    </label>
                                </li>
                            );
                        })}
                    </ul>
                )}

                <button
                    className="boton boton-principal"
                    type="submit"
                    disabled={seleccionados.length !== TOTAL_REVISORES || guardando || articulo.postulacion_abierta}
                >
                    {guardando ? "Guardando..." : "Asignar revisores"}
                </button>
            </form>
        </section>
    );
}