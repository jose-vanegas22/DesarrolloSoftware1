import { obtenerRolActivo } from "../../api/authApi";
import DashboardAutor from "./components/DashboardAutor";
import DashboardGestion from "./components/DashboardGestion";

export default function InicioPage() {
  if (obtenerRolActivo() === "autor") return <DashboardAutor />;
  return <DashboardGestion />; // Administrador y comite: graficos (HU-73) e indicadores (HU-27)
}
