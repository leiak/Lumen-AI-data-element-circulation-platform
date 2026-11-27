/**
 * 全角色浏览器巡检：8 个种子账号逐个登录，点遍各自可见的侧边栏菜单，
 * 记录落地页、404、接口 4xx/5xx 与控制台错误。
 *
 * 依赖本机 Chrome（可用 DECP_CHROME 环境变量指定路径），Node 18+ 自带 WebSocket，
 * 无需安装 playwright 之类的依赖。
 *
 * 用法：node scripts/ui-smoke.mjs [baseUrl]
 */
const BASE = process.argv[2] || 'http://127.0.0.1:8080'
const PORT = 9333

const { spawn } = await import('node:child_process')
const fs = await import('node:fs')
const os = await import('node:os')
const path = await import('node:path')

const CHROME = process.env.DECP_CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'decp-cdp-'))
const chrome = spawn(CHROME, [
  '--headless=new',
  `--remote-debugging-port=${PORT}`,
  `--user-data-dir=${profile}`,
  '--no-first-run',
  '--no-default-browser-check',
  '--disable-gpu',
  '--window-size=1440,900',
  'about:blank',
], { stdio: 'ignore' })

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

async function targets() {
  for (let i = 0; i < 40; i++) {
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/json/list`)
      const list = await r.json()
      if (list.length) return list
    } catch { /* 等待浏览器就绪 */ }
    await sleep(250)
  }
  throw new Error('chrome 未就绪')
}

const list = await targets()
const page = list.find((t) => t.type === 'page')
const ws = new WebSocket(page.webSocketDebuggerUrl)
await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej })

let seq = 0
const pending = new Map()
const consoleErrors = []
const httpErrors = []

ws.onmessage = (ev) => {
  const msg = JSON.parse(ev.data)
  if (msg.id && pending.has(msg.id)) {
    const { resolve, reject } = pending.get(msg.id)
    pending.delete(msg.id)
    if (msg.error) reject(new Error(JSON.stringify(msg.error)))
    else resolve(msg.result)
    return
  }
  if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
    consoleErrors.push(msg.params.args.map((a) => a.value ?? a.description ?? '').join(' ').slice(0, 240))
  }
  if (msg.method === 'Runtime.exceptionThrown') {
    consoleErrors.push('EXC ' + (msg.params.exceptionDetails.exception?.description || '').slice(0, 240))
  }
  if (msg.method === 'Network.responseReceived') {
    const { status, url } = msg.params.response
    if (status >= 400) httpErrors.push(`${status} ${url.replace(BASE, '')}`)
  }
}

function send(method, params = {}) {
  const id = ++seq
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject })
    ws.send(JSON.stringify({ id, method, params }))
  })
}
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', {
    expression, awaitPromise: true, returnByValue: true,
  })
  if (r.exceptionDetails) {
    throw new Error(r.exceptionDetails.text + ' ' + (r.exceptionDetails.exception?.description || ''))
  }
  return r.result.value
}

await send('Page.enable')
await send('Runtime.enable')
await send('Network.enable')

async function goto(url) {
  await send('Page.navigate', { url })
  await sleep(1200)
}

const USERS = [
  ['U000001000001', '系统管理员'],
  ['U000001000002', '合规审查员'],
  ['U000001000003', '财务经办'],
  ['U000001000004', '财务复核'],
  ['U000001000005', '运营管理员'],
  ['U000001000006', '审计查看员'],
  ['U000002000001', '供方业务员'],
  ['U000003000001', '需方业务员'],
]

await goto(BASE + '/')

let fail = 0
for (const [userNo, label] of USERS) {
  const login = await evaluate(`(async () => {
    localStorage.removeItem('decp.session')
    const res = await fetch('/api.decp/ms01-01-001/token/apply/v1', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ userNo: '${userNo}', password: 'Admin@12345' }),
    })
    const body = await res.json()
    if (body.code !== 200) return { ok: false, message: body.message }
    localStorage.setItem('decp.session', JSON.stringify(body.data))
    return { ok: true, role: body.data.roleCode }
  })()`)
  if (!login.ok) {
    console.log(`${label}: 登录失败 ${login.message}`)
    fail++
    continue
  }
  await goto(BASE + '/')
  await sleep(1200)

  const land = await evaluate(`({
    url: location.pathname,
    title: (document.querySelector('.decp-page-title')?.innerText || '').trim(),
    is404: (document.body.innerText || '').includes('页面不存在'),
  })`)

  const items = await evaluate(`(async () => {
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
    const els = [...document.querySelectorAll('.el-menu .el-menu-item')]
    const out = []
    for (const el of els) {
      const text = (el.innerText || '').trim()
      el.click()
      await sleep(900)
      out.push({
        label: text,
        url: location.pathname,
        title: (document.querySelector('.decp-page-title')?.innerText || '').trim(),
        is404: (document.body.innerText || '').includes('页面不存在'),
      })
    }
    return out
  })()`)

  console.log(`\n=== ${label}（${login.role}） 落地 ${land.url} ${land.title || ''}${land.is404 ? ' [404]' : ''} ===`)
  if (land.is404) fail++
  for (const it of items) {
    const errs = httpErrors.splice(0, httpErrors.length)
    const cerr = consoleErrors.splice(0, consoleErrors.length)
    const bad = it.is404 || errs.length > 0
    if (bad) fail++
    console.log(`  ${bad ? 'FAIL' : 'PASS'} ${String(it.label).padEnd(12)} ${it.url.padEnd(22)} ${it.title || '-'}`
      + (errs.length ? `  接口: ${errs.join(' | ')}` : '')
      + (cerr.length ? `  控制台: ${cerr.join(' / ')}` : ''))
  }
  httpErrors.splice(0, httpErrors.length)
  consoleErrors.splice(0, consoleErrors.length)
}

console.log(`\n合计问题: ${fail}`)
ws.close()
chrome.kill()
try { fs.rmSync(profile, { recursive: true, force: true }) } catch { /* chrome 退出前占用，忽略 */ }
process.exit(0)
