import { ref } from 'vue'

import { loadSnapshot, type SettlementSnapshot } from '@/api/settlement'

/** 两张页面共享的快照加载与动作执行状态。 */
export function useSettlement() {
  const snap = ref<SettlementSnapshot | null>(null)
  const loading = ref(true)
  const errorMessage = ref('')
  const notice = ref('')
  const busy = ref(false)

  async function reload() {
    loading.value = true
    errorMessage.value = ''
    try {
      snap.value = await loadSnapshot()
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '两页核对数据读取失败'
    } finally {
      loading.value = false
    }
  }

  async function execute(action: () => Promise<{ message?: string; snapshot?: SettlementSnapshot }>, successPrefix = '') {
    busy.value = true
    errorMessage.value = ''
    notice.value = ''
    try {
      const result = await action()
      notice.value = `${successPrefix}${result.message ?? '操作完成'}`
      if (result.snapshot) {
        snap.value = result.snapshot
      } else {
        await reload()
      }
      return result
    } catch (error) {
      errorMessage.value = error instanceof Error ? error.message : '操作失败'
      return null
    } finally {
      busy.value = false
    }
  }

  return { snap, loading, errorMessage, notice, busy, reload, execute }
}
