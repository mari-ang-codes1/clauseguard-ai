export const statuses = ['PENDING', 'PROCESSING', 'COMPLETED', 'FAILED'] as const
export const risks = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'] as const
export type ContractStatus = typeof statuses[number]
export type RiskLevel = typeof risks[number]
export type ReportFormat = 'markdown' | 'json'

export interface User {
  id: number
  email: string
  created_at: string
}

export interface ContractSummary {
  id: number
  filename: string
  status: ContractStatus
  health_score: number | null
  risk_level: RiskLevel | null
  expiration_date: string | null
  created_at: string
}

export interface RiskyClause {
  title: string
  risk_level: RiskLevel
  quote: string
  impact: string
  suggested_wording: string
}

export interface ContractAudit {
  contract_type: string
  parties: string[]
  expiration_date: string | null
  contract_value: { amount: number; currency: string } | null
  health_score: number
  risk_level: RiskLevel
  risky_clauses: RiskyClause[]
}

export interface ContractDetail extends ContractSummary {
  error_message: string | null
  audit_data: ContractAudit | null
}

export interface ContractPage {
  items: ContractSummary[]
  total: number
  page: number
  page_size: number
}

export interface ContractAccepted {
  contract_id: number
  job_id: string
  status: 'PENDING'
}

export interface DashboardMetrics {
  total_contracts: number
  average_health_score: number | null
  risk_distribution: Record<RiskLevel, number>
  upcoming_expirations: ContractSummary[]
  processing_rate: number
}

export interface ContractFilters {
  status?: ContractStatus
  risk_level?: RiskLevel
  q?: string
  page?: number
  page_size?: number
}
