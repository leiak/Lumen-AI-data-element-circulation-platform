/**
 * 统一 HTTP 客户端。
 *
 * 契约要点（AD01 §五）：
 * - 网关路径为 /api.decp/<服务码>/<接口路径>（点号分隔），应用自身已注册该前缀。
 * - 写操作必须携带 reqID / orgNo / userNo / roleCode 四个报文头，缺失返回 000401。
 * - X-Req-Id 同时是幂等键：同一 reqID 重复提交只会执行一次并回放首次结果。
 * - 统一响应包络 { code, message, data }，code === "200" 为成功。
 */

import axios, { type AxiosRequestConfig } from 'axios'
import { ElMessage } from 'element-plus'

export const SERVICE = {
  USER_ORG: 'ms01-01-001',
  PRODUCT: 'ms09-01-002',
  COMPLIANCE: 'ms01-03-001',
  TRADE: 'ms09-03-002',
  DELIVERY: 'ms09-03-003',
  SETTLEMENT: 'ms03-03-004',
  RECON: 'ms03-04-001',
  AUDIT: 'ms08-05-001',
} as const

export type ServiceCode = (typeof SERVICE)[keyof typeof SERVICE]

/** 业务错误码（与后端 decp_common/errors.py 保持一致）。 */
export const ERR = {
  PARAM_INVALID: '000400',
  MISSING_HEADER: '000401',
  IDEMPOTENT_CONFLICT: '000409',
  FORBIDDEN: '010007',
  TOKEN_INVALID: '010008',
  FORCED_PASSWORD_CHANGE: '010004',
  PRODUCT_NOT_APPROVED: '010011',
  NOT_PAID: '091131',
  /** 对账差异超阈：业务成功但需黄色告警提示，不能当错误弹窗。 */
  RECON_DIFF_ALERT: '030012',
} as const

/** 业务成功但带告警的返回码。 */
const WARN_CODES = new Set<string>([ERR.RECON_DIFF_ALERT])

export class ApiError extends Error {
  readonly code: string
  readonly data: unknown

  constructor(code: string, message: string, data: unknown) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.data = data
  }
}

export interface Envelope<T> {
  code: string | number
  message: string
  data: T
}

/** 会话信息，写操作报文头与角色路由都取自这里。 */
export interface Session {
  accessToken: string
  refreshToken: string
  expiresIn: number
  userNo: string
  orgNo: string
  roleCode: string
  userName?: string
  pwdExpireFlag?: string
}

const SESSION_KEY = 'decp.session'

export function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(SESSION_KEY)
    return raw ? (JSON.parse(raw) as Session) : null
  } catch {
    return null
  }
}

export function saveSession(session: Session | null): void {
  if (session) localStorage.setItem(SESSION_KEY, JSON.stringify(session))
  else localStorage.removeItem(SESSION_KEY)
}

export function clearSession(): void {
  localStorage.removeItem(SESSION_KEY)
}

/**
 * HTTP 头只能承载 ASCII：中文姓名按 RFC 8187 编码为 UTF-8''<percent-encoded>，
 * 后端 decp_common.headers 会按同一前缀还原，避免 nginx 转发后按 latin-1 解码成乱码。
 */
function encodeHeaderValue(value: string): string {
  if (/^[\x20-\x7e]*$/.test(value)) return value
  return `UTF-8''${encodeURIComponent(value)}`
}

/** 写操作报文头取自令牌中的身份，令牌尚未签发时留空由后端拦截。 */
function buildHeaders(svc: ServiceCode, reqId: string): Record<string, string> {
  const session = loadSession()
  const headers: Record<string, string> = {
    'Content-Type': 'application/json;charset=UTF-8',
    'X-Biz-Code': svc,
    'X-Req-Id': reqId,
    'X-Req-Time': new Date().toISOString(),
    'X-Trace-Id': reqId,
    'X-Api-Version': '1.0',
  }
  if (session) {
    headers['Authorization'] = `Bearer ${session.accessToken}`
    headers['X-Org-No'] = session.orgNo
    headers['X-User-No'] = session.userNo
    headers['X-Role-Code'] = session.roleCode
    if (session.userName) headers['X-User-Name'] = encodeHeaderValue(session.userName)
  }
  return headers
}

function newReqId(): string {
  const cryptoObj = globalThis.crypto
  if (cryptoObj?.randomUUID) return cryptoObj.randomUUID()
  return `req-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export interface RequestOptions {
  /** 固定幂等键：重试同一笔业务时传相同值，避免重复写入。 */
  reqId?: string
  /** 直接返回原始包络（如导出接口需要读取 message）。 */
  raw?: boolean
  method?: 'GET' | 'POST'
  /** 不弹出错误提示（调用方自行处理）。 */
  silent?: boolean
}

const http = axios.create({ timeout: 30000 })

/** 令牌续期中的单飞 Promise，避免并发请求重复刷新。 */
let refreshing: Promise<boolean> | null = null

async function refreshAccessToken(): Promise<boolean> {
  if (!refreshing) {
    refreshing = (async () => {
      const session = loadSession()
      if (!session?.refreshToken) return false
      try {
        const resp = await http.post<Envelope<Session>>(
          `/api.decp/${SERVICE.USER_ORG}/token/update/v1`,
          { refreshToken: session.refreshToken },
          { headers: { 'Content-Type': 'application/json;charset=UTF-8' } },
        )
        const body = resp.data
        if (body.code === 200 || body.code === '200') {
          saveSession({ ...session, ...body.data })
          return true
        }
        return false
      } catch {
        return false
      } finally {
        refreshing = null
      }
    })()
  }
  return refreshing
}

async function send<T>(
  svc: ServiceCode,
  path: string,
  payload?: unknown,
  options: RequestOptions = {},
): Promise<T> {
  const reqId = options.reqId ?? newReqId()
  const method = options.method ?? 'POST'
  const headers = buildHeaders(svc, reqId)
  const isForm = typeof FormData !== 'undefined' && payload instanceof FormData
  // multipart 上传必须让浏览器自行带 boundary，不能用固定 JSON 的 Content-Type
  if (isForm) delete headers['Content-Type']
  const config: AxiosRequestConfig = {
    url: `/api.decp/${svc}${path}`,
    method,
    headers,
  }
  if (payload !== undefined && method === 'POST') config.data = payload

  let resp
  try {
    resp = await http.request<Envelope<T>>(config)
  } catch (e) {
    if (!options.silent) ElMessage.error(`网络请求失败：${(e as Error).message}`)
    throw new ApiError('NETWORK', (e as Error).message, null)
  }

  const body = resp.data
  const code = String(body?.code)
  if (code === '200') return (options.raw ? body : body.data) as T

  // 业务成功但带告警（如对账差异超阈 030012）：正常返回数据，只做黄色提示
  if (WARN_CODES.has(code)) {
    ElMessage.warning(body?.message || '业务已完成，但存在需关注的事项')
    return (options.raw ? body : body.data) as T
  }

  // 令牌失效：静默续期一次后重试
  if (code === ERR.TOKEN_INVALID && !options.reqId) {
    const ok = await refreshAccessToken()
    if (ok) return send<T>(svc, path, payload, { ...options, reqId })
  }

  if (!options.silent) ElMessage.error(body?.message || `请求失败(${code})`)
  throw new ApiError(code, body?.message || '请求失败', body?.data)
}

export function request<T>(
  svc: ServiceCode,
  path: string,
  payload?: unknown,
  options?: RequestOptions,
): Promise<T> {
  return send<T>(svc, path, payload, options)
}

/**
 * 下载文件流（I-DELIV-004）。
 *
 * 下载接口同样要求 Bearer 令牌，普通 <a href> 跳转不会带上 Authorization 头，
 * 因此走 axios 取回 Blob 再由浏览器落盘。
 */
export async function downloadFile(
  svc: ServiceCode,
  path: string,
  fileName: string,
): Promise<void> {
  const resp = await http.request<Blob>({
    url: `/api.decp/${svc}${path}`,
    method: 'GET',
    headers: buildHeaders(svc, newReqId()),
    responseType: 'blob',
  })
  const url = URL.createObjectURL(resp.data)
  const a = document.createElement('a')
  a.href = url
  a.download = fileName
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

/** 令牌续期，供应用启动时检查会话有效性。 */
export async function ensureFreshSession(): Promise<boolean> {
  const session = loadSession()
  if (!session) return false
  try {
    const body = await http.get<Envelope<{ total: number }>>(
      `/api.decp/${SERVICE.USER_ORG}/openapi.json`,
    )
    return !!body
  } catch {
    return false
  }
}
