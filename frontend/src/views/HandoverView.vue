<template>
  <section class="page settlement-page" data-testid="handover-page">
    <header class="page-head">
      <div>
        <h2>施工执行交割单</h2>
        <p class="page-desc">
          班组按交接页上的可续范围提交具体段落；已发但现场还未查清是否完成的段落单列核对。
          本页核对 17 号签证减量后的当前结转与可续办区间，未核实已做的地方不会再派给下一班。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/visa-measure" data-testid="link-to-visa-page">前往签证计量单核对旧签证</RouterLink>
        <button class="btn primary" data-testid="reload-handover" type="button" :disabled="loading" @click="reload">
          刷新交接页
        </button>
      </div>
    </header>

    <p v-if="errorMessage" class="error-text" role="alert" data-testid="page-error">{{ errorMessage }}</p>
    <p v-if="notice" class="notice-text" role="status" data-testid="page-notice">{{ notice }}</p>

    <p v-if="loading" role="status">正在读取施工执行交割单…</p>

    <template v-else-if="snap">
      <div class="stat-row">
        <article class="stat-card" data-testid="stat-effective-scope">
          <span class="stat-label">交接页现行范围</span>
          <strong class="stat-value">{{ inv.effective_length }}<em>米</em></strong>
          <span class="stat-sub">{{ rangeText(inv.effective_range) }}（减量生效）</span>
        </article>
        <article class="stat-card" data-testid="stat-carry-done">
          <span class="stat-label">当前结转·已完工</span>
          <strong class="stat-value green">{{ inv.completed_length }}<em>米</em></strong>
          <span class="stat-sub">并集 {{ inv.completed_union.map(rangeText).join('、') }}</span>
        </article>
        <article class="stat-card highlight-blue" data-testid="stat-continuable-range">
          <span class="stat-label">可续办区间</span>
          <strong class="stat-value blue">{{ inv.continuable_length }}<em>米</em></strong>
          <span class="stat-sub continuable-now">{{ inv.continuable_ranges.map(rangeText).join('、') || '暂无可续区间' }}</span>
        </article>
        <article class="stat-card" data-testid="stat-pending-count">
          <span class="stat-label">单列核对段落/事项</span>
          <strong class="stat-value amber">{{ pending.length }}<em>项</em></strong>
          <span class="stat-sub">已发未查清 + 未核实申报</span>
        </article>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h3>交接页段落图（绿色=已实测，橙色=待核，蓝色=可续办，灰色=范围外）</h3>
          <span class="panel-hint">可续范围以核对后的台账状态为准，不按申报长度直接交办</span>
        </div>
        <SegmentBar :rows="snap.handover_page.ledger" :max="12" />
      </div>

      <div class="panel flow-panel">
        <div class="panel-head">
          <h3>题设规定动作（按顺序办理，重复提交自动去重）</h3>
        </div>
        <div class="flow-buttons">
          <button class="btn" data-testid="flow-submit-7-9" type="button" :disabled="busy"
                  @click="submitClaim79">① 提交第7–9米待核申报</button>
          <button class="btn" data-testid="flow-paper-6-8" type="button" :disabled="busy"
                  @click="submitPaper68">② 纸质交班补报第6–8米</button>
          <button class="btn" data-testid="flow-resend-paper" type="button" :disabled="busy"
                  @click="resendPaper">③ 重送6–8补报（验去重）</button>
          <button class="btn primary" data-testid="flow-check-7-9" type="button" :disabled="busy"
                  @click="check79">④ 核对第7–9米还能做哪里</button>
          <button class="btn primary" data-testid="flow-issue-8-9" type="button" :disabled="busy"
                  @click="issue89">⑤ 按第8–9米可续范围出新单交班</button>
        </div>
        <p class="flow-hint">
          闸门：重送补报后完工总长保持 <strong>8 米</strong> 不增加；已完成或已交办的有效范围不越过
          <strong>9 米</strong>；与已实测相交或未裁决的待核段落，不能派给其他班组。
        </p>

        <form class="submit-form" data-testid="custom-segment-form" @submit.prevent="submitCustom">
          <span class="form-title">班组按可续范围提交具体段落：</span>
          <label>起点(米)<input v-model.number="form.start" type="number" min="0" max="12" required data-testid="form-start" /></label>
          <label>终点(米)<input v-model.number="form.end" type="number" min="0" max="12" required data-testid="form-end" /></label>
          <label>班组编号<input v-model="form.crewCode" type="text" required data-testid="form-crew-code" /></label>
          <label>班组名称<input v-model="form.crewName" type="text" required data-testid="form-crew-name" /></label>
          <label>回报类型
            <select v-model="form.kind" data-testid="form-kind">
              <option value="班组执行交割申报">班组执行交割申报（待核实）</option>
              <option value="作业日志回报">作业日志回报（已确认）</option>
              <option value="纸质交班记录">纸质交班记录（已接收）</option>
              <option value="测量员实测">测量员实测（已确认）</option>
            </select>
          </label>
          <button class="btn primary" type="submit" :disabled="busy" data-testid="form-submit">提交段落</button>
        </form>
      </div>

      <div class="panel">
        <div class="panel-head">
          <h3>施工执行交割单清单（实际交办范围）</h3>
        </div>
        <div class="table-scroll">
          <table class="data-table" data-testid="orders-table">
            <thead>
              <tr>
                <th>交割单号</th><th>班组</th><th>交办范围</th><th>现行范围内有效段</th>
                <th>单据状态</th><th>性质/依据</th><th>备注</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="order in orders" :key="order.id" :data-testid="`order-${order.id}`">
                <td><strong>{{ order.order_no }}</strong><br /><span class="muted small">{{ order.id }}</span></td>
                <td>{{ order.crew_code }} {{ order.crew_name }}</td>
                <td>{{ rangeText(order.range) }}（{{ order.range[1] - order.range[0] }} 米）</td>
                <td>{{ effectiveClip(order.range) }}</td>
                <td><span class="badge" :data-status="order.status">{{ order.status }}</span></td>
                <td>{{ order.kind }}<br /><span class="muted small">{{ order.basis }}</span></td>
                <td class="muted">{{ order.note }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="two-col">
        <div class="panel">
          <div class="panel-head">
            <h3>已发但现场未查清段落 · 单列核对</h3>
          </div>
          <div class="table-scroll">
            <table class="data-table" data-testid="pending-table">
              <thead><tr><th>事项</th><th>来源单据</th><th>班组</th><th>段落</th><th>状态</th><th>核对结论</th></tr></thead>
              <tbody>
                <tr v-for="(item, idx) in pending" :key="`${item.ref}-${idx}`"
                    :data-testid="`pending-${item.ref}-${item.range[0]}-${item.range[1]}`">
                  <td>{{ item.type }}<br /><span class="muted small">{{ item.ref }}</span></td>
                  <td>{{ item.doc_no }}</td>
                  <td>{{ item.crew_code }} {{ item.crew_name }}</td>
                  <td><strong>{{ rangeText(item.range) }}</strong></td>
                  <td><span class="badge" :data-status="item.status">{{ item.status }}</span></td>
                  <td class="finding-cell">{{ item.finding }}</td>
                </tr>
                <tr v-if="!pending.length">
                  <td colspan="6" class="empty-state">暂无待核段落</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <h3>第 7–9 米核对记录</h3>
          </div>
          <div v-if="checks.length" class="check-list" data-testid="check-list">
            <article v-for="chk in checks" :key="chk.id" class="check-card" :data-testid="`check-${chk.id}`">
              <header>
                <strong>{{ chk.id }}</strong>
                <span class="muted small">{{ chk.actor }} · {{ chk.created_at.replace('T', ' ').slice(5, 16) }}</span>
              </header>
              <p class="check-range">核对范围：{{ rangeText(chk.range) }}</p>
              <p>已实测覆盖：<span class="tag done">{{ chk.covered.map(rangeText).join('、') || '无' }}</span></p>
              <p>仍可做位置：<span class="tag free">{{ chk.unsupported.map(rangeText).join('、') || '无' }}</span></p>
              <p class="check-conclusion">{{ chk.conclusion }}</p>
            </article>
          </div>
          <p v-else class="muted">尚未执行第 7–9 米核对，可点击上方「④ 核对」。</p>

          <div class="continuation-box" data-testid="continuation-box">
            <h4>最后核对：旧签证 · 当前结转 · 可续办区间</h4>
            <ul>
              <li>旧签证：第 17 号给 <code>L4</code> 原批 <strong>12 米 [0,12]</strong>，原批准依据保留。</li>
              <li>当前结转：减量生效 <strong>9 米 [0,9]</strong>；已实测完工并集 <strong>{{ inv.completed_length }} 米 {{ inv.completed_union.map(rangeText).join('、') }}</strong>。</li>
              <li>可续办区间：<strong class="blue">{{ inv.continuable_ranges.map(rangeText).join('、') || '无' }}</strong>（{{ inv.continuable_length }} 米），由已按新单交班的第二施工班续办（SG-JG-17-02）。</li>
            </ul>
          </div>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive } from 'vue'

import SegmentBar from '@/components/SegmentBar.vue'
import { settlementApi } from '@/api/settlement'
import { useSettlement } from '@/composables/useSettlement'

const { snap, loading, errorMessage, notice, busy, reload, execute } = useSettlement()

const inv = computed(() => snap.value!.invariants)
const orders = computed(() => snap.value!.handover_page.orders)
const pending = computed(() => snap.value!.handover_page.pending_verification)
const checks = computed(() => snap.value!.handover_page.checks)

const form = reactive({
  start: 7,
  end: 9,
  crewCode: 'B-02',
  crewName: '第二施工班',
  kind: '班组执行交割申报',
})

function rangeText(range: [number, number]): string {
  return `第${range[0]}至${range[1]}米`
}

function effectiveClip(range: [number, number]): string {
  const eff = inv.value.effective_range
  const start = Math.max(range[0], eff[0])
  const end = Math.min(range[1], eff[1])
  if (end <= start) return '不在现行生效范围内'
  const clipped: [number, number] = [start, end]
  const crossed = range[1] > eff[1]
  return `${rangeText(clipped)}${crossed ? `（原单到${range[1]}米，${eff[1]}-${range[1]}米裁出范围）` : ''}`
}

async function submitClaim79() {
  await execute(() => settlementApi.submitReport({
    id: 'RP-17-C01', doc_no: 'JB-17-0709', kind: '班组执行交割申报',
    source_label: '施工执行交割单申报', channel: '交接页提交',
    crew_code: 'B-02', crew_name: '第二施工班', order_id: 'JG-17-01',
    start: 7, end: 9, status: '待核实', counted: false,
    dedup_key: 'claim:JG-17-01:7-9', resolve_transit_key: 'transit:lower-half:7-9',
    actor: '第二施工班', title: '申报第7至9米已完成（尚未核实）',
  }))
}

async function submitPaper68() {
  await execute(() => settlementApi.submitReport({
    id: 'RP-17-P01', doc_no: 'ZB-PAPER-0608', kind: '纸质交班记录',
    source_label: '迟到的纸质交班条', channel: '纸质交班',
    crew_code: 'B-02', crew_name: '第二施工班（夜班纸质交班）', order_id: 'JG-17-01',
    start: 6, end: 8, status: '已接收', counted: true,
    dedup_key: 'paper:ZB-PAPER-0608:6-8', actor: '夜班交班人',
    title: '纸质交班记录补报第6至8米',
  }))
}

async function resendPaper() {
  await execute(() => settlementApi.resendReport('RP-17-P01'))
}

async function check79() {
  await execute(() => settlementApi.checkRange(7, 9, '第二施工班·新单交班人'))
}

async function issue89() {
  await execute(() => settlementApi.issueHandover({
    id: 'JG-17-02', order_no: 'SG-JG-17-02',
    title: '施工执行交割单（17号签证·减量后新单）',
    crew_code: 'B-02', crew_name: '第二施工班',
    start: 8, end: 9, status: '已交班', kind: '减量生效后续办交割',
    basis: '17号签证减量生效范围0-9；7-9核对后仅第8至9米无实测来源',
    actor: '项目经理/第二施工班',
  }))
}

async function submitCustom() {
  const counted = form.kind === '作业日志回报' || form.kind === '纸质交班记录' || form.kind === '测量员实测'
  await execute(() => settlementApi.submitReport({
    kind: form.kind,
    doc_no: `CUSTOM-${Date.now()}`,
    crew_code: form.crewCode,
    crew_name: form.crewName,
    start: Number(form.start),
    end: Number(form.end),
    status: counted ? '已确认' : '待核实',
    counted,
    actor: form.crewName,
    title: `班组按可续范围提交第${form.start}至${form.end}米`,
  }))
}

onMounted(reload)
</script>

<style scoped>
.settlement-page { display: block; }
.stat-sub { display: block; font-size: 12px; color: var(--muted, #50665e); margin-top: 6px; }
.stat-value em { font-size: 13px; font-style: normal; margin-left: 4px; color: var(--muted, #50665e); }
.stat-value.green { color: #1f7a52; }
.stat-value.blue { color: #1d4ed8; }
.stat-value.amber { color: #92600a; }
.stat-card.highlight-blue { border-top-color: #2563eb; background: #f5f8ff; }
.continuable-now { font-weight: 700; color: #1d4ed8; }
.panel { background: #fff; border: 1px solid var(--border, #cfdbd5); border-radius: 10px; padding: 16px; margin-bottom: 16px; }
.panel-head { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
.panel-head h3 { margin: 0; font-size: 16px; color: #192e27; }
.panel-hint { font-size: 12px; color: var(--muted, #50665e); }
.two-col { display: grid; grid-template-columns: 1.25fr 1fr; gap: 16px; align-items: start; }
@media (max-width: 1100px) { .two-col { grid-template-columns: 1fr; } }
.notice-text { background: #e7f4ec; border: 1px solid #bfe3cf; color: #176b46; border-radius: 8px; padding: 10px 14px; font-size: 13px; }
.flow-buttons { display: flex; flex-wrap: wrap; gap: 8px; }
.flow-hint { font-size: 12px; color: #50665e; line-height: 1.8; margin: 10px 0 0; }
.submit-form { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin-top: 14px; padding-top: 14px; border-top: 1px dashed var(--border, #cfdbd5); }
.submit-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted, #50665e); }
.submit-form input, .submit-form select { min-height: 38px; border: 1px solid #9eafa4; border-radius: 6px; padding: 6px 8px; font: inherit; min-width: 110px; }
.form-title { font-size: 13px; font-weight: 600; color: #192e27; align-self: center; }
.badge { display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 12px; background: #e6ede7; color: #344e40; white-space: nowrap; }
.badge[data-status='已确认'], .badge[data-status='已交割'], .badge[data-status='已交班'] { background: #dcf3e7; color: #176b46; }
.badge[data-status='确认中'], .badge[data-status='待核实'], .badge[data-status='在途'], .badge[data-status='已核对'] { background: #fbeccb; color: #92600a; }
.badge[data-status='已领单'] { background: #eef2f0; color: #50665e; }
.muted { color: var(--muted, #50665e); }
.small { font-size: 11px; }
.finding-cell { font-size: 12px; line-height: 1.6; color: #344e40; min-width: 220px; }
.check-list { display: flex; flex-direction: column; gap: 10px; max-height: 360px; overflow-y: auto; }
.check-card { border: 1px solid var(--border, #cfdbd5); border-radius: 8px; padding: 12px; background: #fafcfb; }
.check-card header { display: flex; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin-bottom: 6px; }
.check-card p { margin: 4px 0; font-size: 13px; line-height: 1.6; }
.check-range { color: #192e27; }
.tag { display: inline-block; padding: 1px 8px; border-radius: 4px; font-size: 12px; }
.tag.done { background: #dcf3e7; color: #176b46; }
.tag.free { background: #e0eaff; color: #1d4ed8; }
.check-conclusion { color: #344e40; background: #fff; border-left: 3px solid #708c70; padding: 8px 10px; border-radius: 0 6px 6px 0; }
.continuation-box { margin-top: 14px; border-radius: 8px; padding: 14px; background: #f2f7f4; border: 1px solid #bfe3cf; }
.continuation-box h4 { margin: 0 0 8px; font-size: 14px; color: #175849; }
.continuation-box ul { margin: 0; padding-left: 18px; font-size: 13px; line-height: 2; color: #344e40; }
.continuation-box code { background: #e6ede7; border-radius: 4px; padding: 1px 6px; }
.blue { color: #1d4ed8; }
</style>
