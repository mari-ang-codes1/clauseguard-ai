import { FileText, LayoutDashboard, LogOut } from 'lucide-react'
import { useCallback, useMemo, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { Brand } from './components/Brand'
import { ErrorMessage, Loading } from './components/Feedback'
import { AuthPage } from './pages/AuthPage'
import { DashboardPage } from './pages/DashboardPage'
import { ContractPage } from './pages/ContractPage'
import { createApi, type Api } from './services/api'
import { useResource } from './services/useResource'

const sessionKey = 'clauseguard.access_token'
const neverPoll = () => false

export function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem(sessionKey))
  const [expired, setExpired] = useState(false)
  const location = useLocation()

  const onUnauthorized = useCallback(() => {
    if (sessionStorage.getItem(sessionKey) !== token) return
    sessionStorage.removeItem(sessionKey)
    setToken(null)
    setExpired(true)
  }, [token])

  const api = useMemo(() => createApi(token ?? undefined, onUnauthorized), [token, onUnauthorized])

  function startSession(accessToken: string) {
    sessionStorage.setItem(sessionKey, accessToken)
    setExpired(false)
    setToken(accessToken)
  }

  if (!token) {
    if (!['/login', '/registro'].includes(location.pathname)) {
      return <Navigate to="/login" replace state={{ next: location.pathname }} />
    }
    return <AuthPage key={location.pathname} registering={location.pathname === '/registro'}
      expired={expired} onSession={startSession} />
  }

  return <Workspace key={token} api={api} onLogout={() => {
    sessionStorage.removeItem(sessionKey)
    setToken(null)
    setExpired(false)
  }} />
}

function Workspace({ api, onLogout }: { api: Api; onLogout: () => void }) {
  const { data: user, error, retry } = useResource(api.me, neverPoll)
  const { pathname } = useLocation()
  if (['/login', '/registro'].includes(pathname)) return <Navigate to="/" replace />
  if (!user) return <main className="session-loading">
    {error ? <><ErrorMessage message={error} retry={retry} />
      <button className="button secondary" onClick={onLogout}>Cerrar sesión</button></>
      : <Loading label="Cargando tu espacio de trabajo…" />}
  </main>

  return <div className="workspace">
    <aside className="sidebar">
      <NavLink to="/" className="sidebar-brand"><Brand /></NavLink>
      <nav aria-label="Navegación principal">
        <p className="nav-caption">Espacio de trabajo</p>
        <NavLink to="/" end><LayoutDashboard size={18} /> <span>Resumen</span></NavLink>
        <NavLink to="/contratos"><FileText size={18} /> <span>Contratos</span></NavLink>
      </nav>
      <div className="sidebar-bottom">
        <div className="account">
          <span className="avatar">{user.email.slice(0, 2).toUpperCase()}</span>
          <div className="account-name" title={user.email}>{user.email}</div>
          <button type="button" className="icon-button logout" onClick={onLogout} title="Cerrar sesión"
            aria-label="Cerrar sesión"><LogOut size={17} /></button>
        </div>
      </div>
    </aside>
    <div className="workspace-content">
      <header className="topbar"><span>Espacio de trabajo</span><span className="breadcrumb-separator">/</span>
        <strong>{pathname.startsWith('/contratos') ? 'Contratos' : 'Resumen'}</strong>
      </header>
      <main className="page">
        <Routes>
          <Route path="/" element={<DashboardPage api={api} />} />
          <Route path="/contratos" element={<DashboardPage api={api} contractsOnly />} />
          <Route path="/contratos/:id" element={<ContractPage api={api} />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  </div>
}
