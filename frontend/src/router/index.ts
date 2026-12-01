import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import VisaMeasureView from '@/views/VisaMeasureView.vue'
import HandoverView from '@/views/HandoverView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // S11 两张专用页面（连字符为主路径，下划线为与模块 key 对齐的别名）
    { path: '/visa-measure', name: 'visa-measure', component: VisaMeasureView },
    { path: '/visa_measure', redirect: '/visa-measure' },
    { path: '/execution-handover', name: 'execution-handover', component: HandoverView },
    { path: '/execution_handover', redirect: '/execution-handover' },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
