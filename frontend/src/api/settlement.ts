/** S11 签证计量单 / 施工执行交割单专用接口封装。 */
import { fetchJson, request } from './client'

export type Segment = [number, number]

export type LedgerState = '已实测完成' | '待核核对' | '可续办' | '现行范围外'

export interface SourceRef {
  report_id: string
  doc_no: string
  kind: string
  source_label?: string
  crew_code: string
  crew_name: string
  range: Segment
  status: string
  title?: string
}

export interface LedgerRow {
  start: number
  end: number
  length: number
  range: Segment
  state: LedgerState | string
  in_effective: boolean
  completed_sources: SourceRef[]
  claim_sources: SourceRef[]
  order_sources: Array<{
    order_id: string
    order_no: string
    crew_code: string
    crew_name: string
    range: Segment
    status: string
    kind: string
    in_effective: boolean
  }>
  original_basis: string
  dispatchable: boolean
}

export interface ReportRow extends SourceRef {
  id: string
  channel: string
  visa_id: string
  order_id: string | null
  counted: boolean
  dedup_key: string
  retransmit_count: number
  note: string
  received_at?: string
  excluded?: boolean
  exclude_reason?: string
  check_id?: string
}

export interface HandoverOrder {
  id: string
  order_no: string
  title: string
  visa_id: string
  crew_code: string
  crew_name: string
  range: Segment
  status: string
  kind: string
  basis: string
  note: string
  created_at?: string
}

export interface PendingItem {
  type: string
  ref: string
  doc_no: string
  kind: string
  crew_code: string
  crew_name: string
  range: Segment
  status: string
  title: string
  finding: string
  check_id: string | null
}

export interface CheckRecord {
  id: string
  range: Segment
  actor: string
  order_id: string | null
  covered: Segment[]
  unsupported: Segment[]
  source_report_ids: string[]
  claim_report_ids: string[]
  conclusion: string
  created_at: string
}

export interface ExcludedRecord {
  kind: string
  ref: string
  label: string
  reason: string
}

export interface Invariants {
  original_length: number
  original_range: Segment
  effective_length: number
  effective_range: Segment
  completed_length: number
  completed_union: Segment[]
  continuable_length: number
  continuable_ranges: Segment[]
  assigned_effective_union: Segment[]
  effective_covered_union: Segment[]
  effective_covered_max_end: number
  retransmit_dedup_events: number
  excluded_count: number
  cap_9_holds: boolean
  no_accumulation_on_retransmit: boolean
}

export interface SettlementSnapshot {
  scenario: {
    code: string
    title: string
    visa_no: string
    crew_code: string
    crew_name: string
    rule_summary: string[]
  }
  summary: { old_visa: string; current_carry_forward: string; continuable: string }
  visa_page: {
    title: string
    subtitle: string
    sheet: { id: string; sheet_no: string; name: string; pm: string; status: string; note: string }
    visa: {
      id: string
      visa_no: string
      title: string
      approved_crew_code: string
      approved_crew_name: string
      original_length: number
      original_range: Segment
      original_basis: string
      status: string
      current_length: number
      current_range: Segment
      reduction_id: string | null
    }
    reductions: Array<{
      id: string
      from_length: number
      to_length: number
      target_range: Segment
      status: string
      basis_report_ids: string[]
      basis_segments: Array<{ report_id: string; doc_no: string; range: Segment }>
      actor: string
      note: string
      created_at: string
      confirmed_at: string | null
    }>
    ledger: LedgerRow[]
    sources: ReportRow[]
    excluded: ExcludedRecord[]
    invariants: Invariants
  }
  handover_page: {
    title: string
    subtitle: string
    orders: HandoverOrder[]
    pending_verification: PendingItem[]
    checks: CheckRecord[]
    continuable: Segment[]
    ledger: LedgerRow[]
    invariants: Invariants
  }
  events: Array<{ id: string; ts: string; actor: string; action: string; detail: string; kind: string }>
  invariants: Invariants
}

export interface ActionResult {
  ok: boolean
  message: string
  duplicated?: boolean
  [key: string]: unknown
}

export function loadSnapshot(): Promise<SettlementSnapshot> {
  return fetchJson<SettlementSnapshot>('/api/settlement/snapshot')
}

async function postAction<T = ActionResult>(path: string, body: Record<string, unknown> = {}): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  const data = (await response.json()) as T & { ok?: boolean; message?: string }
  if (!response.ok || data.ok === false) {
    throw new Error(data.message || `接口返回 ${response.status}`)
  }
  return data as T
}

export const settlementApi = {
  runFlow: () => postAction<{ ok: boolean; steps: Array<{ step: string; ok: boolean; message: string }>; snapshot: SettlementSnapshot }>(
    '/api/settlement/run-flow',
  ),
  reset: () => postAction<{ ok: boolean; message: string; snapshot: SettlementSnapshot }>('/api/settlement/reset'),
  initiateReduction: (target = 9, basis = ['RP-17-L01']) =>
    postAction('/api/settlement/visas/V17/reductions', { target_length: target, basis_report_ids: basis }),
  confirmReduction: () => postAction('/api/settlement/reductions/confirm', {}),
  submitReport: (body: Record<string, unknown>) => postAction('/api/settlement/reports', body),
  resendReport: (id: string) => postAction(`/api/settlement/reports/${id}/resend`, {}),
  checkRange: (start: number, end: number, actor?: string) =>
    postAction('/api/settlement/checks', { start, end, actor }),
  issueHandover: (body: Record<string, unknown>) => postAction('/api/settlement/handover-orders', body),
  settleSheet: () => postAction('/api/settlement/sheet/settle', {}),
}
