import {
  ArrowLeft, CircleAlert, Download, FileText, Gauge, Lightbulb, LoaderCircle,
} from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { RiskBadge, StatusBadge } from '../components/Badges'
import { ErrorMessage, Loading } from '../components/Feedback'
import { errorMessage, type Api } from '../services/api'
import { useResource } from '../services/useResource'
import type { ContractDetail, ReportFormat, RiskyClause } from '../types/api'
import { formatDate, isActive } from '../types/presentation'

const shouldPoll = (contract: ContractDetail) => isActive(contract.status)

export function ContractPage({ api }: { api: Api }) {
  const { id } = useParams()
  if (!id || !/^\d+$/.test(id) || Number(id) < 1 || Number(id) > 2_147_483_647) {
    return <ErrorMessage message="El identificador de contrato no es válido." />
  }
  return <Detail key={id} api={api} id={Number(id)} />
}

function Detail({ api, id }: { api: Api; id: number }) {
  const [format, setFormat] = useState<ReportFormat>('markdown')
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState('')
  const load = useCallback((signal: AbortSignal) => api.detail(id, signal), [api, id])
  const { data: contract, error, retry } = useResource(load, shouldPoll)
  const audit = contract?.audit_data

  async function download() {
    setDownloading(true)
    setDownloadError('')
    try {
      const blob = await api.report(id, format)
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `clauseguard-contract-${id}.${format === 'json' ? 'json' : 'md'}`
      document.body.append(anchor)
      anchor.click()
      anchor.remove()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (failure) {
      setDownloadError(errorMessage(failure))
    } finally {
      setDownloading(false)
    }
  }

  return <>
    <Link className="back-link" to="/contratos"><ArrowLeft size={17} /> Volver a contratos</Link>
    {error && <ErrorMessage message={error} retry={retry} />}
    {!contract && !error && <Loading label="Cargando auditoría…" />}
    {contract && <>
      <div className="page-heading detail-heading">
        <div><h1>{contract.filename}</h1><div className="detail-status">
          <StatusBadge status={contract.status} />
          {contract.risk_level && <RiskBadge risk={contract.risk_level} />}
          <span>Cargado el {formatDate(contract.created_at)}</span>
        </div></div>
        {audit && contract.status === 'COMPLETED' && <div className="report-actions">
          <select aria-label="Formato del reporte" value={format} disabled={downloading}
            onChange={(event) => setFormat(event.target.value as ReportFormat)}>
            <option value="markdown">Markdown</option><option value="json">JSON</option>
          </select>
          <button className="button primary" disabled={downloading} onClick={() => void download()}>
            {downloading ? <LoaderCircle size={17} className="spin" /> : <Download size={17} />}
            Descargar reporte ejecutivo
          </button>
        </div>}
      </div>
      {downloadError && <ErrorMessage message={downloadError} />}
      {isActive(contract.status) && <section className="card job-card" role="status">
        <span className="kpi-icon tone-blue"><LoaderCircle size={24} className="spin" /></span>
        <div><h2>{contract.status === 'PENDING' ? 'Auditoría en cola' : 'Auditoría en curso'}</h2>
          <p>El estado se actualiza automáticamente mientras se analiza el documento.</p></div>
      </section>}
      {contract.status === 'FAILED' && <section className="card job-card failure" role="alert">
        <CircleAlert size={25} /><div><h2>No se pudo completar la auditoría</h2>
          <p>{contract.error_message ?? 'Revisa el archivo y vuelve a subirlo si deseas intentarlo de nuevo.'}</p></div>
      </section>}
      {audit && contract.status === 'COMPLETED' && <>
        <div className="details-grid">
          <section className="card health-card">
            <span className="kpi-icon tone-blue"><Gauge size={21} /></span>
            <h2>Score de Salud Contractual</h2>
            <div className="detail-score">{audit.health_score}<small> / 100</small></div>
            <div className="health-track" role="meter" aria-label="Score de Salud Contractual"
              aria-valuenow={audit.health_score} aria-valuemin={0} aria-valuemax={100}>
              <span className={`bar-${audit.risk_level.toLowerCase()}`} style={{ width: `${audit.health_score}%` }} />
            </div>
            <RiskBadge risk={audit.risk_level} />
          </section>
          <section className="card metadata-card">
            <div className="section-heading"><h2>Datos del contrato</h2><span className="metric-icon"><FileText size={18} /></span></div>
            <dl>
              <div><dt>Tipo de contrato</dt><dd>{audit.contract_type}</dd></div>
              <div><dt>Partes</dt><dd>{audit.parties.join(', ') || 'Sin identificar'}</dd></div>
              <div><dt>Vencimiento</dt><dd>{formatDate(audit.expiration_date)}</dd></div>
              <div><dt>Valor contractual</dt><dd>{audit.contract_value
                ? new Intl.NumberFormat('es', { style: 'currency', currency: audit.contract_value.currency }).format(audit.contract_value.amount)
                : '—'}</dd></div>
            </dl>
          </section>
        </div>
        <section className="clauses">
          <h2>Cláusulas de riesgo <span>{audit.risky_clauses.length}</span></h2>
          {!audit.risky_clauses.length && <div className="card empty-state">La auditoría no identificó cláusulas de riesgo.</div>}
          {audit.risky_clauses.map((clause, index) => <Clause key={index} clause={clause} />)}
        </section>
      </>}
      {contract.status === 'COMPLETED' && !audit && <ErrorMessage message="La auditoría aún no tiene un reporte disponible." />}
    </>}
  </>
}

function Clause({ clause }: { clause: RiskyClause }) {
  return <article className={`card clause clause-${clause.risk_level.toLowerCase()}`}>
    <div className="clause-heading"><h3>{clause.title}</h3><RiskBadge risk={clause.risk_level} /></div>
    <div className="clause-grid">
      <div><h4>Cita del contrato</h4><blockquote>{clause.quote}</blockquote>
        <h4>Impacto</h4><p>{clause.impact}</p></div>
      <div className="alternative"><h4><Lightbulb size={17} /> Redacción sugerida</h4><p>{clause.suggested_wording}</p></div>
    </div>
  </article>
}
