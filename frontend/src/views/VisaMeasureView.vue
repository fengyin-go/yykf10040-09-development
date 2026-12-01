<template>
  <section class="page settlement-page" data-testid="visa-page">
    <header class="page-head">
      <div>
        <h2>签证计量单</h2>
        <p class="page-desc">
          项目经理按批准的签证和已经施工的工程量交割施工量。本页核对 17 号签证（L4）旧批 12 米、
          减量后生效 9 米、每段原测来源与 L40 同名记录隔离。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn primary" data-testid="run-flow" type="button" :disabled="busy" @click="runPrescribedFlow">
          {{ busy ? '执行中…' : '按题设流程一键执行' }}
        </button>
        <button class="btn" data-testid="reset-scenario" type="button" :disabled="busy" @click="resetScenario">
          重置题设现场
        </button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="page-error">{{ errorMessage }}</p>
    <p v-if="notice" class="notice-text" role="status" data-testid="page-notice">{{ notice }}</p>

    <p v-if="loading" role="status">正在读取签证计量单…</p>

    <template v-else-if="snap">
      <div class="stat-row">
        <article class="stat-card" data-testid="stat-old-visa">
          <span class="stat-label">旧签证原批（17号 / L4）</span>
          <strong class="stat-value">{{ inv.original_length }}<em>米</em></strong>
          <span class="stat-sub">范围 {{ rangeText(inv.original_range) }}，依据保留</span>
        </article>
        <article class="stat-card" data-testid="stat-effective">
          <span class="stat-label">减量后现行生效</span>
          <strong class="stat-value">{{ inv.effective_length }}<em>米</em></strong>
          <span class="stat-sub">范围 {{ rangeText(inv.effective_range) }}（审批已确认）</span>
        </article>
        <article class="stat-card" data-testid="stat-completed">
          <span class="stat-label">已实测完工（并集去重）</span>
          <strong class="stat-value green">{{ inv.completed_length }}<em>米</em></strong>
          <span class="stat-sub">{{ inv.completed_union.map(rangeText).join('、') }}</span>
        </article>
        <article class="stat-card" data-testid="stat-continuable">
          <span class="stat-label">可续办区间</span>
          <strong class="stat-value blue">{{ inv.continuable_length }}<em>米</em></strong>
          <span class="stat-sub">{{ inv.continuable_ranges.map(rangeText).join('、') || '无' }}</span>
        </article>
        <article class="stat-card" data-testid="stat-excluded">
          <span class="stat-label">L40 同名记录排除</span>
          <strong class="stat-value gray">{{ inv.excluded_count }}<em>条</em></strong>
          <span class="stat-sub">同名班组 / 异签证链路不参与</span>
        </article>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h3>现场段落计量图（0–12 米，按实测来源切分）</h3>
          <span class="panel-hint">悬停段落可查看每段原测来源；减量生效边界为第 9 米</span>
        </div>
        <SegmentBar :rows="snap.visa_page.ledger" :max="12" />
      </div>

      <div class="two-col">
        <div class="panel">
          <div class="panel-head">
            <h3>签证与减量审批</h3>
            <span class="badge" :data-status="visa.status">{{ visa.status }}</span>
          </div>
          <dl class="fact-list">
            <dt>签证编号</dt><dd>第 {{ visa.visa_no }} 号 — {{ visa.title }}</dd>
            <dt>批准对象</dt><dd><code>{{ visa.approved_crew_code }}</code> {{ visa.approved_crew_name }}</dd>
            <dt>原批准依据</dt><dd>{{ visa.original_basis }}</dd>
            <dt>计量单</dt><dd>{{ sheet.sheet_no }}（{{ sheet.name }}）· {{ sheet.pm }} · {{ sheet.status }}</dd>
          </dl>
          <div class="inline-actions">
            <button class="btn" data-testid="action-init-reduction" type="button" :disabled="busy" @click="initReduction">
              用4–7回报发起减量到9米
            </button>
            <button class="btn primary" data-testid="action-confirm-reduction" type="button" :disabled="busy" @click="confirmReduction">
              项目经理确认减量生效
            </button>
            <button class="btn ghost" data-testid="action-settle" type="button" :disabled="busy" @click="settleSheet">
              完成计量交割
            </button>
          </div>
          <div v-if="reductions.length" class="table-scroll compact">
            <table class="data-table" data-testid="reduction-table">
              <thead>
                <tr><th>减量单</th><th>由</th><th>到</th><th>状态</th><th>依据回报</th><th>发起人</th></tr>
              </thead>
              <tbody>
                <tr v-for="red in reductions" :key="red.id" :data-testid="`reduction-${red.id}`">
                  <td>{{ red.id }}</td>
                  <td>{{ red.from_length }} 米</td>
                  <td>{{ red.to_length }} 米（{{ rangeText(red.target_range) }}）</td>
                  <td><span class="badge" :data-status="red.status">{{ red.status }}</span></td>
                  <td>{{ red.basis_report_ids.join('、') }}</td>
                  <td>{{ red.actor }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h3>规则与守卫</h3>
          </div>
          <ul class="rule-list" data-testid="rule-list">
            <li v-for="rule in snap.scenario.rule_summary" :key="rule">{{ rule }}</li>
          </ul>
          <div class="guard-box" :class="{ ok: inv.cap_9_holds }" data-testid="cap-guard">
            <strong>总量闸门：</strong>
            完工总长 {{ inv.completed_length }} 米（重传不增加）；已完成或已交办有效并集最大终点
            {{ inv.effective_covered_max_end }} 米，{{ inv.cap_9_holds ? '未越过 9 米 ✅' : '越过 9 米 ❌' }}。
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h3>分段计量台账：这次实际交办的范围与每段原测来源</h3>
        </div>
        <div class="table-scroll">
          <table class="data-table" data-testid="ledger-table">
            <thead>
              <tr>
                <th>段落</th><th>长度</th><th>计量状态</th><th>原测来源（不重复累加）</th>
                <th>申报/待核</th><th>已交办交割单</th><th>原批准依据</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in ledgerRows" :key="`ledger-${row.start}-${row.end}`"
                  :data-testid="`ledger-row-${row.start}-${row.end}`" :data-state="row.state">
                <td><strong>{{ rangeText(row.range) }}</strong></td>
                <td>{{ row.length }} 米</td>
                <td><span class="badge" :data-state="row.state">{{ row.state }}</span></td>
                <td>
                  <div v-if="row.completed_sources.length" class="source-chips">
                    <span v-for="src in row.completed_sources" :key="src.report_id" class="source-chip done"
                          :data-testid="`source-${src.report_id}`">
                      {{ src.report_id }}｜{{ src.kind }}｜{{ src.crew_name }}｜{{ rangeText(src.range) }}
                    </span>
                  </div>
                  <span v-else class="muted">无已确认实测来源</span>
                </td>
                <td>
                  <span v-for="claim in row.claim_sources" :key="claim.report_id" class="source-chip pending">
                    {{ claim.report_id }}｜{{ claim.status }}
                  </span>
                  <span v-if="!row.claim_sources.length" class="muted">—</span>
                </td>
                <td>
                  <span v-for="ord in row.order_sources" :key="ord.order_id" class="order-chip">
                    {{ ord.order_no }}（{{ ord.crew_name }} {{ rangeText(ord.range) }}）
                  </span>
                  <span v-if="!row.order_sources.length" class="muted">—</span>
                </td>
                <td class="muted">{{ row.original_basis }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="two-col">
        <div class="panel">
          <div class="panel-head">
            <h3>实测回报与来源单据</h3>
            <span class="panel-hint">相交回报按段落取并集；重传仅计数不去段落</span>
          </div>
          <div class="table-scroll">
            <table class="data-table" data-testid="source-table">
              <thead>
                <tr><th>回报</th><th>来源类型</th><th>班组</th><th>段落</th><th>状态</th><th>计量</th><th>重传</th></tr>
              </thead>
              <tbody>
                <tr v-for="r in snap.visa_page.sources" :key="r.id" :data-testid="`report-${r.id}`">
                  <td>{{ r.id }}<br /><span class="muted small">{{ r.doc_no }}</span></td>
                  <td>{{ r.kind }}<br /><span class="muted small">{{ r.channel }}</span></td>
                  <td>{{ r.crew_code }} {{ r.crew_name }}</td>
                  <td>{{ rangeText(r.range) }}</td>
                  <td><span class="badge" :data-status="r.status">{{ r.status }}</span></td>
                  <td>{{ r.counted ? '计入并集' : '暂不计' }}</td>
                  <td>{{ r.retransmit_count }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h3>不参与核对的 L40 同名记录</h3>
          </div>
          <div class="table-scroll">
            <table class="data-table" data-testid="excluded-table">
              <thead><tr><th>类别</th><th>对象</th><th>排除原因</th></tr></thead>
              <tbody>
                <tr v-for="item in snap.visa_page.excluded" :key="`${item.kind}-${item.ref}`"
                    :data-testid="`excluded-${item.ref}`">
                  <td>{{ item.kind }}</td>
                  <td>{{ item.label }}</td>
                  <td class="muted">{{ item.reason }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div class="panel">
        <div class="panel-head"><h3>流转记录（随作业日志实做）</h3></div>
        <div class="event-log" data-testid="event-log">
          <div v-for="event in snap.events" :key="event.id" class="event-row">
            <span class="event-ts">{{ event.ts.replace('T', ' ').slice(5, 16) }}</span>
            <span class="event-actor">{{ event.actor }}</span>
            <span class="event-action">{{ event.action }}</span>
            <span class="event-detail">{{ event.detail }}</span>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted } from 'vue'

import SegmentBar from '@/components/SegmentBar.vue'
import { settlementApi } from '@/api/settlement'
import { useSettlement } from '@/composables/useSettlement'

const { snap, loading, errorMessage, notice, busy, reload, execute } = useSettlement()

const inv = computed(() => snap.value!.invariants)
const visa = computed(() => snap.value!.visa_page.visa)
const sheet = computed(() => snap.value!.visa_page.sheet)
const reductions = computed(() => snap.value!.visa_page.reductions)
const ledgerRows = computed(() => snap.value!.visa_page.ledger)

function rangeText(range: [number, number]): string {
  return `第${range[0]}至${range[1]}米`
}

async function runPrescribedFlow() {
  await execute(
    () => settlementApi.runFlow().then((result) => ({
      message: '已按题设顺序执行：发起减量→确认9米→提交7-9待核→纸质补报6-8→重送去重→核对7-9→8-9新单→计量交割',
      snapshot: result.snapshot,
    })),
  )
}

async function resetScenario() {
  await execute(() => settlementApi.reset())
}

async function initReduction() {
  await execute(() => settlementApi.initiateReduction(9))
}

async function confirmReduction() {
  await execute(() => settlementApi.confirmReduction())
}

async function settleSheet() {
  await execute(() => settlementApi.settleSheet())
}

onMounted(reload)
</script>

<style scoped>
.settlement-page { display: block; }
.stat-sub { display: block; font-size: 12px; color: var(--muted, #50665e); margin-top: 6px; }
.stat-value em { font-size: 13px; font-style: normal; margin-left: 4px; color: var(--muted, #50665e); }
.stat-value.green { color: #1f7a52; }
.stat-value.blue { color: #1d4ed8; }
.stat-value.gray { color: #475569; }
.panel { background: #fff; border: 1px solid var(--border, #cfdbd5); border-radius: 10px; padding: 16px; margin-bottom: 16px; }
.panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
.panel-head h3 { margin: 0; font-size: 16px; color: #192e27; }
.panel-hint { font-size: 12px; color: var(--muted, #50665e); }
.two-col { display: grid; grid-template-columns: 1.2fr 1fr; gap: 16px; align-items: start; }
@media (max-width: 1100px) { .two-col { grid-template-columns: 1fr; } }
.fact-list { display: grid; grid-template-columns: 92px 1fr; gap: 8px 12px; margin: 0 0 14px; font-size: 13px; }
.fact-list dt { color: var(--muted, #50665e); }
.fact-list dd { margin: 0; color: #192e27; line-height: 1.6; }
.fact-list code { background: #e6ede7; border-radius: 4px; padding: 1px 6px; font-family: 'IBM Plex Mono', monospace; }
.inline-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; background: #e6ede7; color: #344e40; white-space: nowrap; }
.badge[data-status='已确认'], .badge[data-status='已交割'], .badge[data-state='已实测完成'] { background: #dcf3e7; color: #176b46; }
.badge[data-status='确认中'], .badge[data-status='待核实'], .badge[data-status='在途'], .badge[data-state='待核核对'] { background: #fbeccb; color: #92600a; }
.badge[data-state='可续办'] { background: #e0eaff; color: #1d4ed8; }
.badge[data-state='现行范围外'], .badge[data-status='已领单'] { background: #eef2f0; color: #50665e; }
.notice-text { background: #e7f4ec; border: 1px solid #bfe3cf; color: #176b46; border-radius: 8px; padding: 10px 14px; font-size: 13px; }
.rule-list { margin: 0; padding-left: 18px; font-size: 13px; line-height: 2; color: #344e40; }
.guard-box { margin-top: 12px; border-radius: 8px; padding: 12px; font-size: 13px; line-height: 1.7; background: #f6f8f6; border: 1px solid var(--border, #cfdbd5); }
.guard-box.ok { background: #eef8f2; border-color: #bfe3cf; color: #176b46; }
.source-chips, .order-chip { display: flex; flex-wrap: wrap; gap: 4px; }
.source-chip { display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 4px; margin: 2px 4px 2px 0; }
.source-chip.done { background: #dcf3e7; color: #176b46; }
.source-chip.pending { background: #fbeccb; color: #92600a; }
.order-chip { display: inline-block; font-size: 11px; color: #334e40; background: #eef2f0; border-radius: 4px; padding: 2px 8px; margin: 2px 4px 2px 0; }
.muted { color: var(--muted, #50665e); }
.small { font-size: 11px; }
.compact .data-table th, .compact .data-table td { padding: 7px 9px; font-size: 12px; }
.event-log { max-height: 320px; overflow-y: auto; border: 1px solid var(--border, #cfdbd5); border-radius: 8px; }
.event-row { display: grid; grid-template-columns: 86px 110px 120px 1fr; gap: 10px; padding: 8px 12px; font-size: 12px; border-bottom: 1px solid #eef2ef; align-items: baseline; }
.event-row:last-child { border-bottom: 0; }
.event-ts { color: var(--muted, #50665e); font-family: 'IBM Plex Mono', monospace; }
.event-actor { color: #175849; font-weight: 600; }
.event-action { color: #92600a; white-space: nowrap; }
.event-detail { color: #344e40; line-height: 1.6; }
@media (max-width: 820px) { .event-row { grid-template-columns: 1fr; gap: 2px; } }
</style>
