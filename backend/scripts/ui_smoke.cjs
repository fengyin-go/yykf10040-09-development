/* S11 两张页面的真实浏览器冒烟脚本（CommonJS，用独立目录安装的 puppeteer）。
 * 运行：node /workspace/backend/scripts/ui_smoke.cjs
 * 依赖：/tmp/ui-check/node_modules/puppeteer（含缓存的 chromium）。
 */
const puppeteer = require('/tmp/ui-check/node_modules/puppeteer')

const BASE = 'http://127.0.0.1:5173'
const failures = []
const consoleErrors = []

function check(name, cond, extra = '') {
  console.log(`  [${cond ? 'PASS' : 'FAIL'}] ${name} ${extra}`)
  if (!cond) failures.push(name)
}

async function text(page, selector) {
  const el = await page.$(selector)
  return el ? (await el.evaluate((n) => n.textContent || '')).replace(/\s+/g, ' ').trim() : null
}

async function main() {
  const browser = await puppeteer.launch({
    headless: true,
    executablePath: process.env.CHROME_BIN || undefined,
    args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--disable-gpu'],
  })
  const page = await browser.newPage()
  await page.setViewport({ width: 1440, height: 1200 })
  const failedRequests = []
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text())
  })
  page.on('pageerror', (err) => consoleErrors.push(`pageerror: ${err.message}`))
  page.on('response', (res) => {
    if (res.status() >= 400) failedRequests.push(`${res.status()} ${res.url()}`)
  })

  // ---------- 页面一：签证计量单 ----------
  await page.goto(`${BASE}/visa-measure`, { waitUntil: 'networkidle2', timeout: 60000 })
  await page.waitForSelector('[data-testid="visa-page"]', { timeout: 15000 })
  await page.waitForSelector('[data-testid="ledger-row-8-9"]', { timeout: 15000 })
  await new Promise((r) => setTimeout(r, 600))

  const visaH2 = await text(page, '[data-testid="visa-page"] h2')
  check('签证计量单标题', visaH2 === '签证计量单', visaH2 || '')
  const statOld = await text(page, '[data-testid="stat-old-visa"]')
  check('旧签证原批12米', statOld.includes('12') && statOld.includes('第0至12米'), statOld || '')
  const statEff = await text(page, '[data-testid="stat-effective"]')
  check('现行生效9米', statEff.includes('9') && statEff.includes('第0至9米'), statEff || '')
  const statDone = await text(page, '[data-testid="stat-completed"]')
  check('已实测完工8米', statDone.includes('8') && statDone.includes('第0至8米'), statDone || '')
  const statFree = await text(page, '[data-testid="stat-continuable"]')
  check('可续办1米[8,9]', statFree.includes('1') && statFree.includes('第8至9米'), statFree || '')

  const seg89 = await page.$('[data-testid="segment-8-9"]')
  check('段落条 8-9 标记可续办', seg89 && (await seg89.evaluate((n) => n.dataset.state)) === '可续办')
  const seg67 = await page.$('[data-testid="segment-6-7"]')
  check('段落条 6-7 存在（相交段）', !!seg67)

  const ledger89State = await text(page, '[data-testid="ledger-row-8-9"] .badge')
  check('台账 8-9 状态=可续办', ledger89State === '可续办', ledger89State || '')
  const ledger67 = await text(page, '[data-testid="ledger-row-6-7"]')
  check('台账 6-7 含两份来源', ledger67.includes('RP-17-L01') && ledger67.includes('RP-17-P01'), ledger67 || '')
  const ledger04 = await text(page, '[data-testid="ledger-row-0-4"]')
  check('台账 0-4 来源测量员', ledger04.includes('RP-17-S01') && ledger04.includes('测量员实测'), ledger04 || '')
  const excludedL40 = await text(page, '[data-testid="excluded-L40"]')
  check('L40 班组在排除清单', !!excludedL40 && excludedL40.includes('L40'), excludedL40 || '')
  const excludedReport = await page.$('[data-testid="excluded-RP-L40-S1"]')
  check('L40 实测记录被排除展示', !!excludedReport)
  const capGuard = await text(page, '[data-testid="cap-guard"]')
  check('9米闸门通过文案', capGuard.includes('未越过 9 米'), capGuard || '')
  await page.screenshot({ path: '/tmp/ui-check/visa-measure.png', fullPage: true })

  // 别名路由跳转
  await page.goto(`${BASE}/visa_measure`, { waitUntil: 'networkidle2' })
  await page.waitForSelector('[data-testid="visa-page"]', { timeout: 15000 })
  check('/visa_measure 别名重定向到签证计量单', page.url().includes('/visa-measure'), page.url())

  // ---------- 页面二：施工执行交割单 ----------
  await page.goto(`${BASE}/execution-handover`, { waitUntil: 'networkidle2', timeout: 60000 })
  await page.waitForSelector('[data-testid="handover-page"]', { timeout: 15000 })
  await page.waitForSelector('[data-testid="order-JG-17-02"]', { timeout: 15000 })
  await new Promise((r) => setTimeout(r, 600))

  const handH2 = await text(page, '[data-testid="handover-page"] h2')
  check('施工执行交割单标题', handH2 === '施工执行交割单', handH2 || '')
  const order1 = await text(page, '[data-testid="order-JG-17-01"]')
  check('旧单 JG-17-01 保留4-10', order1.includes('SG-JG-17-01') && order1.includes('第4至10米'), order1 || '')
  check('旧单有效裁切到0-9内的4-9', order1.includes('第4至9米') && order1.includes('裁出范围'), order1 || '')
  const order2 = await text(page, '[data-testid="order-JG-17-02"]')
  check('新单 JG-17-02 为8-9', order2.includes('SG-JG-17-02') && order2.includes('第8至9米') && order2.includes('已交班'), order2 || '')

  const pendingClaim = await page.$('[data-testid="pending-RP-17-C01-7-9"]')
  check('待核区列出 7-9 申报', !!pendingClaim)
  const pendingOld = await page.$('[data-testid="pending-JG-17-01-8-9"]')
  check('待核区列出旧单已发未清 8-9', !!pendingOld)
  const contBox = await text(page, '[data-testid="continuation-box"]')
  check('结尾三核对含旧签证12', contBox.includes('12 米 [0,12]'), contBox || '')
  check('结尾三核对含结转8米', contBox.includes('8 米') && contBox.includes('第0至8米'), contBox || '')
  check('结尾三核对含可续8-9', contBox.includes('第8至9米'), contBox || '')
  const checkCard = await page.$('[data-testid^="check-CHK-"]')
  check('7-9 核对记录卡片存在', !!checkCard)
  await page.screenshot({ path: '/tmp/ui-check/handover.png', fullPage: true })

  // 导航互链
  await page.click('[data-testid="link-to-visa-page"]')
  await page.waitForSelector('[data-testid="visa-page"]', { timeout: 15000 })
  check('页面二可跳转页面一', page.url().includes('/visa-measure'), page.url())

  const realErrors = consoleErrors.filter((e) => !/favicon|Download the Vue Devtools/i.test(e))
  const realFailed = failedRequests.filter((u) => !/favicon\.ico/.test(u))
  check('浏览器无控制台错误', realErrors.length === 0, realErrors.slice(0, 3).join(' | '))
  check('无意外的 4xx/5xx 资源请求', realFailed.length === 0, realFailed.slice(0, 3).join(' | '))

  await browser.close()
  if (failures.length) {
    console.error(`\n❌ UI 冒烟失败 ${failures.length} 项：${failures.join('；')}`)
    process.exit(1)
  }
  console.log('\n✅ 两张页面真实浏览器渲染与关键数据断言全部通过，截图：/tmp/ui-check/*.png')
}

main().catch((err) => {
  console.error(err)
  process.exit(2)
})
