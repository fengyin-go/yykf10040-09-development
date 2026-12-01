<template>
  <div class="segment-bar-wrap" data-testid="segment-bar">
    <div class="segment-track" :style="{ height: `${trackHeight}px` }">
      <div
        v-for="row in rows"
        :key="`${row.start}-${row.end}`"
        class="segment-cell"
        :class="stateClass(row.state)"
        :style="cellStyle(row)"
        :data-testid="`segment-${row.start}-${row.end}`"
        :data-state="row.state"
        :title="tooltip(row)"
      >
        <span class="segment-label">{{ row.start }}–{{ row.end }}</span>
      </div>
    </div>
    <div v-if="showTicks" class="segment-ticks">
      <span
        v-for="tick in ticks"
        :key="tick"
        class="segment-tick"
        :style="{ left: `${(tick / max) * 100}%` }"
      >{{ tick }}</span>
    </div>
    <div class="segment-legend">
      <span v-for="item in legend" :key="item.state" class="legend-chip">
        <i class="legend-swatch" :class="item.cls"></i>{{ item.state }}
      </span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { LedgerRow } from '@/api/settlement'

const props = withDefaults(
  defineProps<{
    rows: LedgerRow[]
    max?: number
    trackHeight?: number
    showTicks?: boolean
  }>(),
  { max: 12, trackHeight: 40, showTicks: true },
)

const ticks = computed(() => Array.from({ length: props.max + 1 }, (_, i) => i))

function stateClass(state: string): string {
  if (state === '已实测完成') return 'seg-done'
  if (state === '待核核对') return 'seg-pending'
  if (state === '可续办') return 'seg-free'
  return 'seg-out'
}

function cellStyle(row: LedgerRow): Record<string, string> {
  return {
    left: `${(row.start / props.max) * 100}%`,
    width: `${((row.end - row.start) / props.max) * 100}%`,
  }
}

function tooltip(row: LedgerRow): string {
  const sources = row.completed_sources
    .map((s) => `${s.report_id} ${s.kind}（${s.crew_name}）`)
    .join('；')
  const claims = row.claim_sources.map((s) => `${s.report_id} ${s.status}`).join('；')
  return `第${row.start}至${row.end}米｜${row.state}${sources ? `｜实测来源：${sources}` : ''}${claims ? `｜申报：${claims}` : ''}`
}

const legend = [
  { state: '已实测完成', cls: 'seg-done' },
  { state: '待核核对', cls: 'seg-pending' },
  { state: '可续办', cls: 'seg-free' },
  { state: '现行范围外', cls: 'seg-out' },
]
</script>

<style scoped>
.segment-bar-wrap { width: 100%; }
.segment-track { position: relative; width: 100%; border-radius: 8px; overflow: hidden; background: #eef2ef; border: 1px solid var(--border, #cfdbd5); }
.segment-cell {
  position: absolute; top: 0; bottom: 0;
  display: flex; align-items: center; justify-content: center;
  border-right: 1px solid rgba(255, 255, 255, 0.75);
  font-size: 11px; color: #fff; cursor: default;
  transition: filter 0.15s ease;
}
.segment-cell:hover { filter: brightness(1.08); z-index: 2; }
.segment-label { white-space: nowrap; text-shadow: 0 1px 2px rgba(0, 0, 0, 0.25); }
.seg-done { background: #2f9e6e; }
.seg-pending {
  background: repeating-linear-gradient(45deg, #d99a2b, #d99a2b 6px, #b97f16 6px, #b97f16 12px);
}
.seg-free { background: #2563eb; }
.seg-out {
  background: repeating-linear-gradient(45deg, #c3ccd4, #c3ccd4 6px, #aeb8c2 6px, #aeb8c2 12px);
  color: #334155; text-shadow: none;
}
.segment-ticks { position: relative; height: 18px; margin-top: 2px; }
.segment-tick {
  position: absolute; transform: translateX(-50%);
  font-size: 10px; color: var(--muted, #50665e); font-family: 'IBM Plex Mono', monospace;
}
.segment-legend { display: flex; flex-wrap: wrap; gap: 12px; margin-top: 6px; }
.legend-chip { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #344e40; }
.legend-swatch { width: 14px; height: 10px; border-radius: 3px; display: inline-block; }
.legend-swatch.seg-done { background: #2f9e6e; }
.legend-swatch.seg-pending { background: repeating-linear-gradient(45deg, #d99a2b, #d99a2b 3px, #b97f16 3px, #b97f16 6px); }
.legend-swatch.seg-free { background: #2563eb; }
.legend-swatch.seg-out { background: #c3ccd4; }
</style>
