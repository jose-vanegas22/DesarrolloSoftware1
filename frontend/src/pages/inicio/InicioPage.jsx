import { obtenerRolActivo } from "../../api/authApi";
import DashboardAutor from "./components/DashboardAutor";

export default function InicioPage() {
  if (obtenerRolActivo() === "autor") return <DashboardAutor />;
  return <h1>Inicio</h1>; // Aqui ira el dashboard de administracion y comite (HU-27 y HU-73)
}