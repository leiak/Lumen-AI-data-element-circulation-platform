/**
 * 接口类型定义。
 *
 * 全部字段名为 camelCase（后端 data 字段统一风格）；金额为字符串（DECIMAL(18,2)，
 * 禁止前端转浮点）；比例为字符串（DECIMAL(5,4)）；时间为 yyyy-MM-dd HH:mm:ss，
 * 日期为 yyyy-MM-dd。
 *
 * 注意分页结构不统一：
 * - user/query、recon/query  → totalCount / pageNo / pageSize / list
 * - data-product/query       → total / prodList / pageNum / pageSize
 * - audit-log/query          → total + totalCount / list + logList
 */

/** 写操作通用返回。 */
export interface OperateResult {
  operateResult: string
  auditLogNo: string
  affectedCount: number
  effectiveTime: string
  bizNo: string | null
}

export interface PageResult<T> {
  totalCount: number
  pageNo: number
  pageSize: number
  list: T[]
}

/* ---------------------------------------------------------------- 用户组织 */

export interface UserItem {
  userNo: string
  userName: string
  userType: string
  orgCode: string
  maskIdCard: string | null
  maskMobile: string | null
  status: string
  crtTime: string | null
}

export interface UserAddResult {
  userNo: string
  status: string
  maskIdCard: string | null
  crtTime: string
}

export interface LoginResult {
  accessToken: string
  refreshToken: string
  expiresIn: number
  pwdExpireFlag: string
  userNo: string
  orgNo: string
  roleCode: string
}

/* -------------------------------------------------------------------- 产品 */

export interface ProductItem {
  prodNo: string
  prodName: string
  prodForm: string
  categoryCode: string
  grade: string
  supplierOrg: string
  versionNo: number
  status: string
  samplePath: string | null
  maskFlag: string
  readOnly: boolean
  crtTime: string | null
  updTime: string | null
}

/** 产品目录分页结构与标准分页不同。 */
export interface ProductQueryResult {
  total: number
  prodList: ProductItem[]
  maskFlag: string
  pageNum: number
  pageSize: number
}

export interface ProductAddResult {
  prodNo: string
  status: string
  versionNo: number
  maskFlag: string
  reviewNo: string | null
}

export interface ProductUpdateResult {
  prodNo: string
  status: string
  versionNo: number
  auditLogNo: string
}

export interface ProductFreezeResult {
  prodNo: string
  status: string
  listingEffect: string
  auditLogNo: string
}

export interface ProductUploadResult {
  prodNo: string | null
  samplePath: string
  maskFlag: string
  uploadTime: string
}

export interface CategoryResult {
  operateResult: string
  categoryCode: string
  leafFlag: string
  status?: string
  auditLogNo: string
}

export interface GradePolicyResult {
  operateResult: string
  policyCode: string
  policyStatus: string
  auditLogNo: string
}

/* ---------------------------------------------------------------- 合规审查 */

export interface ReviewAddResult {
  reviewNo: string
  status: string
  submitTime: string
}

export interface ReviewAuditResult {
  reviewNo: string
  status: string
  reviewTime: string
  eventFlag: string
}

/* ------------------------------------------------------------ 挂牌与交易 */

export interface ListingApplyResult {
  listingNo: string
  prodNo: string
  price: string
  currency: string
  validDays: number
  status: string
  expireDate: string
  auditLogNo: string
}

export interface ListingAuditResult {
  listingNo: string
  status: string
  expireDate: string | null
  auditResult: string
  rejectReason: string | null
  auditLogNo: string
}

export interface ListingUpdateResult {
  listingNo: string
  status: string
  oldPrice: string
  newPrice: string
  priceSnapshot: string
  notifyCount: number
  auditLogNo: string
}

export interface ListingFreezeResult {
  listingNo: string
  status: string
  reason: string | null
  auditLogNo: string
}

export interface OrderAddResult {
  orderNo: string
  listingNo: string
  prodNo: string
  quantity: number
  unitPrice: string
  totalAmount: string
  currency: string
  status: string
  payChannel: string | null
  auditLogNo: string
}

export interface OrderUpdateResult {
  orderNo: string
  action: string
  status: string
  cancelReason?: string
  refundNo?: string
  refundFlowNo?: string
  originalFlowNo?: string
  refundAmount?: string
  voucherNo?: string | null
  delayFlag?: string
  auditLogNo: string
}

export interface PaymentCommitResult {
  orderNo: string
  payFlowNo: string
  payChannel: string
  amount: string
  status: string
  payParams: Record<string, unknown> | null
  auditLogNo: string
}

export interface PaymentCallbackResult {
  orderNo: string
  payFlowNo?: string
  status: string | null
  payTime?: string
  channelFlowNo?: string
  duplicate?: boolean
  callbackStatus?: string
  auditLogNo?: string
}

export interface ContractAddResult {
  contractNo: string
  orderNo: string
  contractAmount: string
  currency: string
  effectiveDate: string
  expireDate: string
  status: string
  signAFlag: string
  signBFlag: string
  auditLogNo: string
}

export interface ContractCommitResult {
  contractNo: string
  orderNo: string
  status: string
  signSide: string
  signAFlag: string
  signBFlag: string
  signTime: string
  auditLogNo: string
}

/* ------------------------------------------------------------------ 交付 */

export interface VoucherAddResult {
  voucherNo: string
  orderNo: string
  deliveryMode: string
  dataHash: string | null
  maskFlag: string
  status: string
  deliveryTime: string | null
  auditLogNo: string
}

export interface VoucherCommitResult {
  voucherNo: string
  orderNo: string
  dataHash: string
  maskFlag: string
  status: string
  deliveryTime: string
  auditLogNo: string
}

export interface VoucherUploadResult {
  voucherNo: string
  orderNo: string
  fileName: string
  fileSize: number
  dataHash: string
  uploadTime: string
}

export interface VoucherApproveResult {
  voucherNo: string
  orderNo: string
  status: string
  confirmType: string
  confirmTime: string
  confirmUser: string
  auditLogNo: string
}

/* ------------------------------------------------------------ 结算与分账 */

export interface SettlementAddResult {
  settleNo: string
  orderNo: string
  status: string
  totalAmount: string
  settleDate: string
  preparedUser: string
}

export interface SplitDetailItem {
  payeeOrg: string
  payeeRole: string
  ratio: string
  amount: string
  status: string
}

export interface SplitCallResult {
  settleNo: string
  splitDetails: SplitDetailItem[]
  ratioSum: string
  settleStatus: string
}

export interface SettlementAuditResult {
  settleNo: string
  status: string
  auditedUser: string
  auditTime: string
  auditLogNo: string
}

export interface SettlementCommitResult {
  settleNo: string
  status: string
  payTime: string
  amount: string
  auditLogNo: string
}

export interface SplitRuleResult {
  ruleCode: string
  status: string
  supplierRatio: string
  platformRatio: string
  effectiveDate: string
  expireDate: string
  auditLogNo: string
}

/* ------------------------------------------------------------ 对账与统计 */

export interface ReconCallResult {
  reconNo: string
  reconDate: string
  channel: string
  status: string
  systemCount: number
  channelCount: number
  systemAmount: string
  channelAmount: string
  diffAmount: string
  diffCount: number
  freezeCount: number
  simulatedBill: boolean
  auditLogNo: string
}

export interface ReconItem {
  reconNo: string
  reconDate: string
  channel: string
  systemCount: number
  channelCount: number
  systemAmount: string
  channelAmount: string
  diffAmount: string
  diffCount: number
  status: string
  handleUser: string | null
  handleNote: string | null
  crtTime: string | null
}

export interface TradeStatRow {
  groupKey: string
  orderCount: number
  tradeAmount: string
  settleAmount: string
  refundAmount: string
}

export interface TradeStatResult {
  startDate: string
  endDate: string
  groupBy: string
  statRows: TradeStatRow[]
  totalAmount: string
  orderCount: number
  settleAmount: string
  refundAmount: string
}

/** 导出接口只返回对象存储键与文件名，没有可直接下载的 URL。 */
export interface ExportResult {
  exportFileId: string
  fileName: string
  rowCount?: number
  fileSize?: number
  total?: number
  totalCount?: number
  maskFlag?: string
  auditLogNo?: string
}

/* ------------------------------------------------------------------ 审计 */

export interface AuditLogItem {
  logNo: string
  bizDomain: string
  bizNo: string
  actionType: string
  operUser: string
  operOrg: string
  operTime: string
  operIp: string | null
  /** 审计快照内部键为大写下划线 ORM 列名，敏感列值为 "***"。 */
  beforeValue: Record<string, unknown> | null
  afterValue: Record<string, unknown> | null
  resultFlag: string
  traceId: string | null
}

export interface AuditQueryResult {
  total: number
  totalCount: number
  pageNo: number
  pageSize: number
  list: AuditLogItem[]
  logList: AuditLogItem[]
  maskFlag: string
}
