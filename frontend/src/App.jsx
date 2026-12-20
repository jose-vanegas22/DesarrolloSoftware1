import { BrowserRouter, Navigate, Route, Routes } from "react-router";
import MenuPrincipal from "./components/MenuPrincipal";
import RutaProtegida from "./components/RutaProtegida";
import AccesoPage from "./pages/acceso/AccesoPage";
import InicioPage from "./pages/inicio/InicioPage";
import PerfilPage from "./pages/perfil/PerfilPage";
import SeleccionarRolPage from "./pages/seleccionar-rol/SeleccionarRolPage";
import UsuariosPage from "./pages/usuarios/UsuariosPage";
import ConferenciasPage from "./pages/conferencias/ConferenciasPage";
import SalasPage from "./pages/salas/SalasPage";
import SesionesPage from "./pages/agenda/SesionesPage";
import AgendaConsultaPage from "./pages/agenda/AgendaConsultarPage";
import PostularArticuloPage from "./pages/articulos/PostularArticuloPage";
import ArticulosPage from "./pages/articulos/ArticulosPage";
import ArticuloDetallePage from "./pages/articulos/ArticuloDetallePage";
import AsignarRevisoresPage from "./pages/articulos/AsignarRevisoresPage";
import EditarArticuloPage from "./pages/articulos/EditarArticuloPage";
import MisRevisionesPage from "./pages/articulos/MisRevisionesPage";


export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/inicio" replace />} />
        <Route element={<AccesoPage />}>
          <Route path="/login" element={null} />
          <Route path="/registro" element={null} />
          <Route path="/recuperar" element={null} />
        </Route>
        <Route
          path="/seleccionar-rol"
          element={
            <RutaProtegida requiereRol={false}>
              <SeleccionarRolPage />
            </RutaProtegida>
          }
        />
        <Route
          element={
            <RutaProtegida>
              <MenuPrincipal />
            </RutaProtegida>
          }
        >
          <Route path="/inicio" element={<InicioPage />} />
          <Route
            path="/usuarios"
            element={
              <RutaProtegida roles={["administrador", "comite"]}>
                <UsuariosPage />
              </RutaProtegida>
            }
          />
          <Route path="/conferencias" element={<ConferenciasPage />} />
          <Route
            path="/salas"
            element={
              <RutaProtegida roles={["administrador", "comite"]}>
                <SalasPage />
              </RutaProtegida>
            }
          />
          <Route
            path="/conferencias/:id/sesiones"
            element={
              <RutaProtegida roles={["administrador", "comite"]}>
                <SesionesPage />
              </RutaProtegida>
            }
          />
          <Route path="/conferencias/:id/agenda" element={<AgendaConsultaPage />} />
          <Route path="/articulos" element={<ArticulosPage />} />
          <Route path="/articulos/:id" element={<ArticuloDetallePage />} />
          <Route path="/articulos/:id/revisores" element={<RutaProtegida roles={["comite"]}>
            <AsignarRevisoresPage />
          </RutaProtegida>}
          />
          <Route
            path="/articulos/:id/editar"
            element={
              <RutaProtegida roles={["autor"]}>
                <EditarArticuloPage />
              </RutaProtegida>
            }
          />
          <Route
            path="/articulos/postular"
            element={
              <RutaProtegida roles={["autor"]}>
                <PostularArticuloPage />
              </RutaProtegida>
            }
          />
          <Route
            path="/mis-revisiones"
            element={
              <RutaProtegida roles={["comite"]}>
                <MisRevisionesPage />
              </RutaProtegida>
            }
          />
          <Route path="/perfil" element={<PerfilPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/inicio" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
