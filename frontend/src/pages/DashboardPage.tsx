import {
  Activity, ArrowRight, CalendarDays, ChevronLeft, ChevronRight,
  FileSearch, FileText, Gauge, LoaderCircle, Search, ShieldCheck, Sparkles, Upload as UploadIcon,
} from 'lucide-react'
import { useCallback, useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { RiskBadge, StatusBadge } from '../components/Badges'
import { ErrorMessage, Loading } from '../components/Feedback'
import { Upload, validatePdf } from '../components/Upload'
import { errorMessage, type Api } from '../services/api'
import { useResource } from '../services/useResource'
import {
  risks, statuses, type ContractAccepted, type ContractStatus, type DashboardMetrics, type RiskLevel,
} from '../types/api'
import { formatDate, formatNumber, riskLabel, statusLabel } from '../types/presentation'

const pageSize = 8
const shouldPoll = (data: { active: number }) => data.active > 0

export function DashboardPage({ api, contractsOnly = false }: { api: Api; contractsOnly?: boolean }) {
  const [status, setStatus] = useState<ContractStatus | ''>('')
  const [risk, setRisk] = useState<RiskLevel | ''>('')
  const [search, setSearch] = useState('')
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(1)
  const [busy, setBusy] = useState<'demo' | 'upload' | null>(null)
  const [actionError, setActionError] = useState('')
  const [lastContract, setLastContract] = useState<ContractAccepted | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)

  const load = useCallback(async (signal: AbortSignal) => {
    const [metrics, contracts, active] = await Promise.all([
      api.metrics(signal),
      api.list({ q: query, status: status || undefined, risk_level: risk || undefined, page, page_size: pageSize }, signal),
      api.activeCount(signal),
    ])
    return { metrics, contracts, active }
  }, [api, page, query, risk, status])
  const { data, error, retry } = useResource(load, shouldPoll)

  async function enqueue(file?: File) {
    if (busy) return
    setActionError('')
    setLastContract(null)
    if (file) {
      const validationError = validatePdf(file)
      if (validationError) {
        setActionError(validationError)
        return
      }
    }

    setBusy(file ? 'upload' : 'demo')
    try {
      const accepted = file ? await api.upload(file) : await api.demo()
      setLastContract(accepted)
      setPage(1)
      setStatus('')
      setRisk('')
      setSearch('')
      setQuery('')
    } catch (failure) {
      setActionError(errorMessage(failure))
    } finally {
      setBusy(null)
      retry()
    }
  }

  function applySearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPage(1)
    setQuery(search.trim())
  }

  return <>
    <div className="page-heading">
      <div>
        <h1>{contractsOnly ? 'Contratos' : 'Panel de auditoría'}</h1>
        <p>{contractsOnly ? 'Busca contratos y revisa el estado de sus auditorías.' : 'Revisa el estado, los riesgos y los vencimientos de tus contratos.'}</p>
      </div>
      <button className="button primary" disabled={busy !== null} onClick={() => inputRef.current?.click()}>
        {busy === 'upload' ? <LoaderCircle size={17} className="spin" /> : <UploadIcon size={17} />}
        {busy === 'upload' ? 'Subiendo PDF…' : 'Subir contrato'}
      </button>
    </div>

    <section className="hero">
      <div className="hero-content">
        <h2>Audita un contrato de ejemplo</h2>
        <p>Explora una auditoría con un contrato SaaS de muestra.</p>
        <button className="button demo-button" disabled={busy !== null} onClick={() => void enqueue()}>
          {busy === 'demo' ? <LoaderCircle className="spin" size={17} /> : <Sparkles size={17} />}
          {busy === 'demo' ? 'Encolando…' : 'Probar Contrato Demo (1 clic)'}
          <ArrowRight size={16} />
        </button>
      </div>
      <div className="hero-art" aria-hidden="true">
        <div className="art-ring ring-large" /><div className="art-ring ring-small" />
        <div className="hero-document"><FileSearch size={69} strokeWidth={0.95} /></div>
        <div className="hero-shield"><ShieldCheck size={30} strokeWidth={1.5} /></div>
      </div>
    </section>

    {actionError && <ErrorMessage message={actionError} />}
    {lastContract && <div className="feedback success" role="status">
      <ShieldCheck size={18} /><span>Contrato enviado a auditoría.</span>
      <Link className="inline-link" to={`/contratos/${lastContract.contract_id}`}>Ver estado <ArrowRight size={14} /></Link>
    </div>}
    {error && <ErrorMessage message={error} retry={retry} />}

    {!contractsOnly && <Kpis metrics={data?.metrics} />}
    <div className="overview-grid">
      {!contractsOnly && <RiskDistribution metrics={data?.metrics} />}
      <section className="card upload-card">
        <h2>Subir un PDF</h2>
        <Upload inputRef={inputRef} busy={busy !== null} onFile={(file) => void enqueue(file)} />
      </section>
    </div>

    <section className="card contracts-card">
      <div className="table-heading">
        <div><h2>{contractsOnly ? 'Todos los contratos' : 'Contratos recientes'}</h2>
          {data && data.active > 0 && <p className="live-status" role="status"><span className="status-dot" />
            {data.active} {data.active === 1 ? 'auditoría activa' : 'auditorías activas'}
          </p>}
        </div>
        <div className="filters">
          <form className="search-field" onSubmit={applySearch}>
            <button className="icon-button" type="submit" aria-label="Buscar"><Search size={17} /></button>
            <input aria-label="Buscar por nombre" value={search} placeholder="Buscar contrato" maxLength={255}
              onChange={(event) => {
                setSearch(event.target.value)
                if (!event.target.value) { setQuery(''); setPage(1) }
              }} />
          </form>
          <select aria-label="Filtrar por estado" value={status}
            onChange={(event) => { setStatus(event.target.value as ContractStatus | ''); setPage(1) }}>
            <option value="">Todos los estados</option>
            {statuses.map((item) => <option value={item} key={item}>{statusLabel[item]}</option>)}
          </select>
          <select aria-label="Filtrar por riesgo" value={risk}
            onChange={(event) => { setRisk(event.target.value as RiskLevel | ''); setPage(1) }}>
            <option value="">Todos los riesgos</option>
            {risks.map((item) => <option value={item} key={item}>{riskLabel[item]}</option>)}
          </select>
        </div>
      </div>
      {!data && !error && <Loading label="Cargando contratos…" />}
      {data && <div className="table-scroll" role="region" aria-label="Tabla de contratos" tabIndex={0}>
        <table>
          <thead><tr><th>Contrato</th><th>Estado</th><th>Riesgo</th><th>Score</th><th>Fecha de carga</th><th><span className="sr-only">Detalle</span></th></tr></thead>
          <tbody>{data.contracts.items.map((contract) => <tr key={contract.id}>
            <td><Link className="file-link" to={`/contratos/${contract.id}`}><span className="file-icon"><FileText size={17} /></span>
              <span>{contract.filename}</span></Link></td>
            <td><StatusBadge status={contract.status} /></td>
            <td><RiskBadge risk={contract.risk_level} /></td>
            <td className="score-cell">{contract.health_score ?? '—'}</td>
            <td>{formatDate(contract.created_at)}</td>
            <td><Link className="icon-button table-action" to={`/contratos/${contract.id}`}
              aria-label={`Ver ${contract.filename}`}><ArrowRight size={17} /></Link></td>
          </tr>)}</tbody>
        </table>
      </div>}
      {data?.contracts.items.length === 0 && <div className="empty-state">
        <span className="file-icon"><FileSearch size={21} /></span>
        <strong>{query || status || risk ? 'No hay contratos que coincidan' : 'Aún no hay contratos'}</strong>
        <p>{query || status || risk ? 'Prueba otra búsqueda o ajusta los filtros.' : 'Sube un PDF o prueba el contrato demo para empezar.'}</p>
      </div>}
      {data && data.contracts.total > pageSize && <div className="pagination">
        <span>Página {page} de {Math.ceil(data.contracts.total / pageSize)}</span>
        <button className="icon-button" aria-label="Página anterior" disabled={page <= 1}
          onClick={() => setPage(page - 1)}><ChevronLeft size={18} /></button>
        <button className="icon-button" aria-label="Página siguiente" disabled={page * pageSize >= data.contracts.total}
          onClick={() => setPage(page + 1)}><ChevronRight size={18} /></button>
      </div>}
    </section>

    {!contractsOnly && !!data?.metrics.upcoming_expirations.length && <section className="card expiry-card">
      <h2>Próximos vencimientos</h2>
      <ul>{data.metrics.upcoming_expirations.map((contract) => <li key={contract.id}>
        <Link to={`/contratos/${contract.id}`}><FileText size={16} /> {contract.filename}</Link>
        <span>{formatDate(contract.expiration_date)}</span>
      </li>)}</ul>
    </section>}
  </>
}

function Kpis({ metrics }: { metrics?: DashboardMetrics }) {
  const values = [
    { label: 'Score de Salud promedio', value: metrics?.average_health_score, suffix: '/ 100',
      hint: 'Contratos auditados', icon: Gauge, tone: 'blue' },
    { label: 'Total de contratos', value: metrics?.total_contracts,
      hint: 'En tu espacio de trabajo', icon: FileText, tone: 'violet' },
    { label: 'Vencen pronto', value: metrics?.upcoming_expirations.length,
      hint: 'Próximos 30 días', icon: CalendarDays, tone: 'amber' },
    { label: 'Tasa de procesamiento', value: metrics?.processing_rate, suffix: '%',
      hint: 'Auditorías con estado final', icon: Activity, tone: 'green' },
  ]
  return <section className="kpi-grid grid" aria-label="Indicadores de auditoría">
    {values.map(({ label, value, suffix, hint, icon: Icon, tone }) => <article className="card kpi" key={label}>
      <span className={`kpi-icon tone-${tone}`}><Icon size={20} /></span>
      <p>{label}</p>
      <div className="kpi-value">{value == null ? '—' : formatNumber(value)}{suffix && value != null && <small>{suffix}</small>}</div>
      <span className="kpi-hint">{hint}</span>
    </article>)}
  </section>
}

function RiskDistribution({ metrics }: { metrics?: DashboardMetrics }) {
  return <section className="card risk-card">
    <div className="section-heading"><div><h2>Distribución de riesgo</h2><p>Contratos con auditoría completada</p></div>
      <span className="metric-icon"><Activity size={18} /></span>
    </div>
    <div className="risk-bar" aria-hidden="true">{risks.map((risk) => {
      const count = metrics?.risk_distribution[risk] ?? 0
      return count > 0 && <span key={risk} className={`bar-${risk.toLowerCase()}`} style={{ flex: count }} />
    })}</div>
    <ul className="risk-legend">{risks.map((risk) => <li key={risk}>
      <span className={`status-dot bar-${risk.toLowerCase()}`} /><span>{riskLabel[risk]}</span>
      <strong>{metrics?.risk_distribution[risk] ?? '—'}</strong>
    </li>)}</ul>
  </section>
}
