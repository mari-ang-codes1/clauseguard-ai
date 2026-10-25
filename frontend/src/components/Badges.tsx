import { LoaderCircle } from 'lucide-react'
import type { ContractStatus, RiskLevel } from '../types/api'
import { riskLabel, statusLabel } from '../types/presentation'

export function RiskBadge({ risk }: { risk: RiskLevel | null }) {
  return risk ? <span className={`badge risk-${risk.toLowerCase()}`}>
    <span className="status-dot" />{riskLabel[risk]}
  </span> : <span className="muted">—</span>
}

export function StatusBadge({ status }: { status: ContractStatus }) {
  return <span className={`badge state-${status.toLowerCase()}`}>
    {status === 'PROCESSING' ? <LoaderCircle size={13} className="spin" /> : <span className="status-dot" />}
    {statusLabel[status]}
  </span>
}
