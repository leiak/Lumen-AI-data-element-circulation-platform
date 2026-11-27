/**
 * 枚举字典与展示格式化。
 *
 * 状态取值全部来自后端枚举（00-glossary §三 / 各服务 service.py），
 * 前端只做展示映射，不自行创造状态值。
 */

export type TagType = 'success' | 'info' | 'warning' | 'danger' | 'primary'

/** 通用状态映射：值 → { 文本, 标签色 }。 */
export interface StatusMeta {
  label: string
  type: TagType
}

const def = (label: string, type: TagType = 'info'): StatusMeta => ({ label, type })

export const USER_STATUS: Record<string, StatusMeta> = {
  ACTIVE: def('正常', 'success'),
  LOCKED: def('锁定', 'warning'),
  INVALID: def('作废', 'danger'),
}

export const USER_TYPE: Record<string, StatusMeta> = {
  STAFF: def('内部员工'),
  EXTERNAL: def('外部人员'),
  SYSTEM: def('系统用户'),
}

export const ORG_TYPE: Record<string, StatusMeta> = {
  SUPPLIER: def('供方'),
  BUYER: def('需方'),
  OPERATOR: def('运营方'),
}

export const DATA_SCOPE: Record<string, StatusMeta> = {
  ALL: def('全域'),
  ORG: def('本组织'),
  SELF: def('仅本人'),
}

export const PRODUCT_STATUS: Record<string, StatusMeta> = {
  DRAFT: def('草稿', 'info'),
  PENDING: def('待审', 'warning'),
  ACTIVE: def('已生效', 'success'),
  SUSPENDED: def('已暂停', 'warning'),
  INVALID: def('已归档', 'danger'),
}

export const GRADE: Record<string, StatusMeta> = {
  L1: def('L1 公开'),
  L2: def('L2 内部'),
  L3: def('L3 受控'),
  L4: def('L4 敏感'),
}

export const PROD_FORM: Record<string, StatusMeta> = {
  DATASET: def('数据集'),
  API: def('API 服务'),
  REPORT: def('报表'),
}

export const REVIEW_STATUS: Record<string, StatusMeta> = {
  PENDING: def('待审查', 'warning'),
  APPROVED: def('通过', 'success'),
  REJECTED: def('驳回', 'danger'),
}

export const LISTING_STATUS: Record<string, StatusMeta> = {
  PENDING: def('待审核', 'warning'),
  ACTIVE: def('挂牌中', 'success'),
  REJECTED: def('审核驳回', 'danger'),
  CANCELLED: def('已撤回', 'info'),
}

export const ORDER_STATUS: Record<string, StatusMeta> = {
  PENDING_PAY: def('待支付', 'warning'),
  PAID: def('已支付', 'success'),
  DELIVERING: def('交付中', 'primary'),
  FINISHED: def('已完成', 'success'),
  CANCELLED: def('已取消', 'info'),
  REFUNDED: def('已退款', 'danger'),
}

export const CONTRACT_STATUS: Record<string, StatusMeta> = {
  DRAFT: def('草稿', 'info'),
  PENDING: def('待签署', 'warning'),
  SIGNED: def('已签署', 'success'),
}

export const VOUCHER_STATUS: Record<string, StatusMeta> = {
  DELIVERING: def('交付中', 'primary'),
  CONFIRMED: def('已确认', 'success'),
  DISPUTED: def('争议中', 'danger'),
}

export const SETTLEMENT_STATUS: Record<string, StatusMeta> = {
  DRAFT: def('草稿', 'info'),
  PENDING: def('待复核', 'warning'),
  APPROVED: def('复核通过', 'success'),
  REJECTED: def('复核驳回', 'danger'),
  SETTLED: def('已付账', 'success'),
}

export const RECON_STATUS: Record<string, StatusMeta> = {
  BALANCED: def('平账', 'success'),
  UNBALANCED: def('有差异', 'danger'),
}

export const AUDIT_ACTION: Record<string, StatusMeta> = {
  ADD: def('新增'),
  UPDATE: def('修改'),
  DELETE: def('删除'),
  AUDIT: def('审核'),
  EXPORT: def('导出'),
  PAY: def('支付'),
  SPLIT: def('分账'),
}

/** 审计业务域：01 基座 / 03 结算对账 / 08 审计 / 09 产品交易交付。 */
export const BIZ_DOMAIN: Record<string, string> = {
  '01': '平台基座',
  '03': '结算对账',
  '08': '审计',
  '09': '产品交易交付',
}

export const PAY_CHANNEL: Record<string, string> = {
  WECHAT: '微信支付',
  ALIPAY: '支付宝',
  BANK: '网银',
}

export const DELIVERY_MODE: Record<string, string> = {
  API: '接口交付',
  FILE: '文件交付',
}

export const GROUP_BY: Record<string, string> = {
  DAY: '按日',
  MONTH: '按月',
  CHANNEL: '按渠道',
  ORG: '按组织',
}

/** 取状态映射，未知值回退为原样展示。 */
export function meta(
  dict: Record<string, StatusMeta>,
  value?: string | null,
): StatusMeta {
  if (!value) return def('-')
  return dict[value] ?? def(value)
}

/** 金额展示：后端给的是 DECIMAL(18,2) 字符串，补千分位且不转浮点。 */
export function money(value?: string | number | null): string {
  if (value === null || value === undefined || value === '') return '-'
  const text = String(value)
  const negative = text.startsWith('-')
  const body = negative ? text.slice(1) : text
  const [intPart, decPart = '00'] = body.split('.')
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
  return `${negative ? '-' : ''}${grouped}.${decPart}`
}

/** 比例展示：后端给的是 DECIMAL(5,4) 字符串。 */
export function ratio(value?: string | number | null): string {
  if (value === null || value === undefined || value === '') return '-'
  const num = Number(value)
  if (Number.isNaN(num)) return String(value)
  return `${(num * 100).toFixed(2)}%`
}

/** 生成幂等键：一次业务动作一个值，重试复用。 */
export function newReqId(): string {
  const cryptoObj = globalThis.crypto
  if (cryptoObj?.randomUUID) return cryptoObj.randomUUID()
  return `req-${Date.now()}-${Math.random().toString(16).slice(2)}`
}

/** 今天（yyyy-MM-dd），用于对账日期与统计区间默认值。 */
export function today(): string {
  return new Date().toISOString().slice(0, 10)
}

/** 近 N 天的起止日期。 */
export function recentRange(days: number): { startDate: string; endDate: string } {
  const end = new Date()
  const start = new Date(end.getTime() - days * 86400000)
  const fmt = (d: Date) => d.toISOString().slice(0, 10)
  return { startDate: fmt(start), endDate: fmt(end) }
}
