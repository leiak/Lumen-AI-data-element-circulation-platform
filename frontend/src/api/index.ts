/**
 * 接口调用层：与后端 46 个接口一一对应，路径与参数名严格按 OpenAPI 定义。
 *
 * 约定：
 * - 查询也是 POST（AD01 §一：对象操作一律 POST，仅下载用 GET）。
 * - 写操作的 reqId 由调用方在「打开表单/首次提交」时生成并锁定，重试复用同一值，
 *   避免后端幂等键把第二次提交回放成第一次的结果。
 */

import { SERVICE, downloadFile, request } from './http'
import type {
  AuditQueryResult,
  CategoryResult,
  ContractAddResult,
  ContractCommitResult,
  ExportResult,
  GradePolicyResult,
  ListingApplyResult,
  ListingAuditResult,
  ListingFreezeResult,
  ListingUpdateResult,
  LoginResult,
  OperateResult,
  OrderAddResult,
  OrderUpdateResult,
  PageResult,
  PaymentCallbackResult,
  PaymentCommitResult,
  ProductAddResult,
  ProductFreezeResult,
  ProductQueryResult,
  ProductUpdateResult,
  ProductUploadResult,
  ReconCallResult,
  ReconItem,
  ReviewAddResult,
  ReviewAuditResult,
  SettlementAddResult,
  SettlementAuditResult,
  SettlementCommitResult,
  SplitCallResult,
  SplitRuleResult,
  TradeStatResult,
  UserAddResult,
  UserItem,
  VoucherAddResult,
  VoucherApproveResult,
  VoucherCommitResult,
  VoucherUploadResult,
} from './types'

/* ============================================================ 用户组织档案 */

export const userApi = {
  /** I-USER-001 用户注册（免 JWT） */
  add: (body: {
    userName: string
    idCardNo: string
    mobile: string
    orgCode: string
    password: string
    email?: string
    userType?: string
  }) => request<UserAddResult>(SERVICE.USER_ORG, '/user/add/v1', body, { silent: true }),

  /** I-USER-002 用户查询（分页） */
  query: (body: {
    pageNo?: number
    pageSize?: number
    userName?: string | null
    orgCode?: string | null
    status?: string | null
  }) => request<PageResult<UserItem>>(SERVICE.USER_ORG, '/user/query/v1', body),

  /** I-USER-003 组织新增 */
  addOrg: (
    body: {
      orgCode: string
      orgName: string
      orgType: string
      parentOrgCode?: string | null
      uscc?: string | null
      contactMobile?: string | null
    },
    reqId?: string,
  ) => request<OperateResult>(SERVICE.USER_ORG, '/org/add/v1', body, { reqId }),

  /** I-USER-004 组织修改 */
  updateOrg: (
    body: {
      orgCode: string
      action: string
      orgName?: string | null
      contactMobile?: string | null
      reason?: string | null
    },
    reqId?: string,
  ) => request<OperateResult>(SERVICE.USER_ORG, '/org/update/v1', body, { reqId }),

  /** I-USER-005 角色授权 */
  addUserRole: (
    body: { userNo: string; roleCode: string; orgCode?: string | null },
    reqId?: string,
  ) => request<OperateResult>(SERVICE.USER_ORG, '/user-role/add/v1', body, { reqId }),

  /** I-USER-006 登录令牌申请（免 JWT） */
  login: (body: { userNo: string; password: string; channelCode?: string }) =>
    request<LoginResult>(SERVICE.USER_ORG, '/token/apply/v1', body, { silent: true }),

  /** I-USER-007 令牌刷新（免 JWT） */
  refresh: (body: { refreshToken: string }) =>
    request<LoginResult>(SERVICE.USER_ORG, '/token/update/v1', body, { silent: true }),

  /** I-USER-008 角色修改 */
  updateRole: (
    body: {
      roleCode: string
      action: string
      roleName?: string | null
      roleDesc?: string | null
      mutexRoleCode?: string | null
      dataScope?: string | null
    },
    reqId?: string,
  ) => request<OperateResult>(SERVICE.USER_ORG, '/role/update/v1', body, { reqId }),

  /** I-USER-009 字典维护 */
  updateStdCode: (
    body: {
      codeType: string
      codeValue: string
      codeName: string
      sortNo?: number
      status?: string
      remark?: string | null
    },
    reqId?: string,
  ) => request<OperateResult>(SERVICE.USER_ORG, '/std-code/update/v1', body, { reqId }),
}

/* ============================================================== 数据产品域 */

export const productApi = {
  /** I-PROD-001 产品登记 */
  add: (
    body: {
      prodName: string
      categoryCode: string
      grade: string
      sourceDesc: string
      samplePath?: string | null
      prodForm: string
    },
    reqId?: string,
  ) => request<ProductAddResult>(SERVICE.PRODUCT, '/data-product/add/v1', body, { reqId }),

  /** I-PROD-002 样本上传（multipart） */
  upload: (file: File, prodNo?: string) => {
    const form = new FormData()
    form.append('file', file)
    if (prodNo) form.append('prodNo', prodNo)
    return request<ProductUploadResult>(SERVICE.PRODUCT, '/data-product/upload/v1', form, {
      silent: true,
    })
  },

  /** I-PROD-003 产品目录检索（分页结构为 total/prodList） */
  query: (body: {
    keyword?: string | null
    prodNo?: string | null
    categoryCode?: string | null
    prodForm?: string | null
    grade?: string | null
    status?: string | null
    supplierOrg?: string | null
    pageNum?: number
    pageSize?: number
  }) => request<ProductQueryResult>(SERVICE.PRODUCT, '/data-product/query/v1', body),

  /** I-PROD-004 产品变更（升版重审） */
  update: (
    body: {
      prodNo: string
      changeType: string
      versionNo: number
      prodName?: string | null
      sourceDesc?: string | null
      categoryCode?: string | null
      grade?: string | null
      prodForm?: string | null
      samplePath?: string | null
    },
    reqId?: string,
  ) => request<ProductUpdateResult>(SERVICE.PRODUCT, '/data-product/update/v1', body, { reqId }),

  /** I-PROD-005 产品下架归档 */
  freeze: (
    body: { prodNo: string; operateType: string; reason: string; approveFlag?: string | null },
    reqId?: string,
  ) => request<ProductFreezeResult>(SERVICE.PRODUCT, '/data-product/freeze/v1', body, { reqId }),

  /** I-PROD-006 分类新增 */
  addCategory: (
    body: {
      categoryCode: string
      categoryName: string
      parentCode?: string | null
      sortNo?: number
    },
    reqId?: string,
  ) => request<CategoryResult>(SERVICE.PRODUCT, '/product-category/add/v1', body, { reqId }),

  /** I-PROD-007 分类修改 */
  updateCategory: (
    body: {
      categoryCode: string
      categoryName?: string | null
      sortNo?: number
      status?: string | null
    },
    reqId?: string,
  ) => request<CategoryResult>(SERVICE.PRODUCT, '/product-category/update/v1', body, { reqId }),

  /** I-PROD-008 分级策略新增 */
  addGradePolicy: (
    body: {
      policyCode?: string | null
      grade: string
      maskRule: string
      deliveryModeLimit?: string | null
      approvalRequired?: string | null
      effectiveDate: string
      expireDate: string
      status?: string | null
    },
    reqId?: string,
  ) => request<GradePolicyResult>(SERVICE.PRODUCT, '/grade-policy/add/v1', body, { reqId }),

  /** I-PROD-009 分级策略修改 */
  updateGradePolicy: (
    body: {
      policyCode: string
      maskRule?: string | null
      deliveryModeLimit?: string | null
      approvalRequired?: string | null
      effectiveDate?: string | null
      expireDate?: string | null
      status?: string | null
    },
    reqId?: string,
  ) => request<GradePolicyResult>(SERVICE.PRODUCT, '/grade-policy/update/v1', body, { reqId }),
}

/* ================================================================ 合规审查 */

export const complianceApi = {
  /** I-COMP-001 审查单创建 */
  add: (body: { prodNo: string; applicantUser?: string | null }, reqId?: string) =>
    request<ReviewAddResult>(SERVICE.COMPLIANCE, '/compliance-review/add/v1', body, { reqId }),

  /** I-COMP-002 审查结论提交 */
  audit: (
    body: { reviewNo: string; reviewResult: string; rejectReason?: string | null },
    reqId?: string,
  ) => request<ReviewAuditResult>(SERVICE.COMPLIANCE, '/compliance-review/audit/v1', body, {
    reqId,
  }),
}

/* ================================================================ 挂牌交易 */

export const tradeApi = {
  /** I-LIST-001 挂牌申请 */
  applyListing: (
    body: { prodNo: string; price: number | string; currency?: string | null; validDays: number },
    reqId?: string,
  ) => request<ListingApplyResult>(SERVICE.TRADE, '/listing/apply/v1', body, { reqId }),

  /** I-LIST-002 挂牌审核 */
  auditListing: (
    body: { listingNo: string; auditResult: string; rejectReason?: string | null },
    reqId?: string,
  ) => request<ListingAuditResult>(SERVICE.TRADE, '/listing/audit/v1', body, { reqId }),

  /** I-LIST-003 挂牌调价（operateType 仅 REPRICE） */
  updateListing: (
    body: {
      listingNo: string
      operateType?: string | null
      newPrice?: number | string | null
      reason?: string | null
    },
    reqId?: string,
  ) => request<ListingUpdateResult>(SERVICE.TRADE, '/listing/update/v1', body, { reqId }),

  /** I-LIST-004 挂牌撤回 */
  freezeListing: (
    body: { listingNo: string; reason?: string | null },
    reqId?: string,
  ) => request<ListingFreezeResult>(SERVICE.TRADE, '/listing/freeze/v1', body, { reqId }),

  /** I-ORDER-001 订单创建 */
  addOrder: (
    body: {
      listingNo: string
      quantity?: number | null
      payChannel?: string | null
      totalAmount?: number | string | null
      currency?: string | null
    },
    reqId?: string,
  ) => request<OrderAddResult>(SERVICE.TRADE, '/trade-order/add/v1', body, { reqId }),

  /** I-ORDER-002 订单取消与退款 */
  updateOrder: (
    body: {
      orderNo: string
      action: string
      voucherNo?: string | null
      refundReason?: string | null
      refundAmount?: number | string | null
      refundMethod?: string | null
      reason?: string | null
    },
    reqId?: string,
  ) => request<OrderUpdateResult>(SERVICE.TRADE, '/trade-order/update/v1', body, { reqId }),

  /** I-ORDER-003 支付提交 */
  commitPayment: (
    body: { orderNo: string; payChannel: string },
    reqId?: string,
  ) => request<PaymentCommitResult>(SERVICE.TRADE, '/payment/commit/v1', body, { reqId }),

  /** I-ORDER-004 支付回调（渠道验签，免 JWT） */
  syncPaymentCallback: (body: {
    channel: string
    channelFlowNo: string
    orderNo: string
    amount: number | string
    callbackBody?: string | null
    success: boolean
  }) => request<PaymentCallbackResult>(SERVICE.TRADE, '/payment-callback/sync/v1', body, {
    silent: true,
  }),

  /** I-CONT-001 合同创建 */
  addContract: (
    body: {
      orderNo: string
      contractAmount: number | string
      effectiveDate: string
      expireDate: string
      currency?: string | null
      contractFilePath?: string | null
    },
    reqId?: string,
  ) => request<ContractAddResult>(SERVICE.TRADE, '/trade-contract/add/v1', body, { reqId }),

  /** I-CONT-002 合同签署 */
  commitContract: (
    body: {
      contractNo: string
      signSide: string
      signTime?: string | null
    },
    reqId?: string,
  ) => request<ContractCommitResult>(SERVICE.TRADE, '/trade-contract/commit/v1', body, { reqId }),
}

/* ================================================================ 数据交付 */

export const deliveryApi = {
  /** I-DELIV-001 交付发起 */
  add: (
    body: {
      orderNo: string
      deliveryMode: string
      dataHash?: string | null
      maskFlag?: string | null
    },
    reqId?: string,
  ) => request<VoucherAddResult>(SERVICE.DELIVERY, '/delivery-voucher/add/v1', body, { reqId }),

  /** I-DELIV-002 交付完成提交 */
  commit: (
    body: { voucherNo: string; dataHash: string; maskFlag?: string | null },
    reqId?: string,
  ) => request<VoucherCommitResult>(SERVICE.DELIVERY, '/delivery-voucher/commit/v1', body, {
    reqId,
  }),

  /** I-DELIV-003 交付确认 */
  approve: (body: { voucherNo: string; remark?: string | null }, reqId?: string) =>
    request<VoucherApproveResult>(SERVICE.DELIVERY, '/delivery-voucher/approve/v1', body, {
      reqId,
    }),

  /** I-DELIV-002 交付文件上传（multipart，服务端中转落私有存储，供 I-DELIV-004 下载） */
  upload: (voucherNo: string, file: File) => {
    const form = new FormData()
    form.append('voucherNo', voucherNo)
    form.append('file', file)
    return request<VoucherUploadResult>(SERVICE.DELIVERY, '/delivery-voucher/upload/v1', form, {
      silent: true,
    })
  },

  /** I-DELIV-004 交付数据下载（GET 文件流，需带令牌，故走 Blob 下载） */
  download: (voucherNo: string) =>
    downloadFile(
      SERVICE.DELIVERY,
      `/delivery-voucher/download/v1?voucherNo=${encodeURIComponent(voucherNo)}`,
      `${voucherNo}.bin`,
    ),
}

/* ============================================================ 结算与分账 */

export const settlementApi = {
  /** I-SETTLE-001 结算单生成 */
  add: (body: { voucherNo: string; orderNo: string; settleDate?: string | null }, reqId?: string) =>
    request<SettlementAddResult>(SERVICE.SETTLEMENT, '/settlement/add/v1', body, { reqId }),

  /** I-SETTLE-002 分账执行 */
  split: (body: { settleNo: string }, reqId?: string) =>
    request<SplitCallResult>(SERVICE.SETTLEMENT, '/split/call/v1', body, { reqId }),

  /** I-SETTLE-003 结算复核 */
  audit: (
    body: { settleNo: string; auditResult: string; rejectReason?: string | null },
    reqId?: string,
  ) => request<SettlementAuditResult>(SERVICE.SETTLEMENT, '/settlement/audit/v1', body, {
    reqId,
  }),

  /** I-SETTLE-004 结算付账 */
  commit: (body: { settleNo: string }, reqId?: string) =>
    request<SettlementCommitResult>(SERVICE.SETTLEMENT, '/settlement/commit/v1', body, { reqId }),

  /** I-SETTLE-005 分账规则新增 */
  addSplitRule: (
    body: {
      ruleName: string
      supplierRatio: number | string
      platformRatio: number | string
      effectiveDate: string
      expireDate: string
      status?: string | null
    },
    reqId?: string,
  ) => request<SplitRuleResult>(SERVICE.SETTLEMENT, '/split-rule/add/v1', body, { reqId }),

  /** I-SETTLE-006 分账规则修改 */
  updateSplitRule: (
    body: {
      ruleCode: string
      action?: string | null
      ruleName?: string | null
      supplierRatio?: number | string | null
      platformRatio?: number | string | null
      effectiveDate?: string | null
      expireDate?: string | null
      status?: string | null
    },
    reqId?: string,
  ) => request<SplitRuleResult>(SERVICE.SETTLEMENT, '/split-rule/update/v1', body, { reqId }),
}

/* ============================================================ 对账与统计 */

export const reconApi = {
  /** I-RECON-001 对账执行（差异超阈返回 030012 告警码，仍属成功） */
  call: (
    body: { reconDate: string; channel: string; billFilePath?: string | null },
    reqId?: string,
  ) => request<ReconCallResult>(SERVICE.RECON, '/recon/call/v1', body, { reqId }),

  /** I-RECON-002 对账结果查询（分页） */
  query: (body: {
    pageNo?: number
    pageSize?: number
    startDate?: string | null
    endDate?: string | null
    channel?: string | null
    status?: string | null
  }) => request<PageResult<ReconItem>>(SERVICE.RECON, '/recon/query/v1', body),

  /** I-RECON-003 交易统计查询 */
  tradeStat: (body: { startDate: string; endDate: string; groupBy?: string | null }) =>
    request<TradeStatResult>(SERVICE.RECON, '/trade-stat/query/v1', body),

  /** I-RECON-004 统计报表导出 */
  exportTradeStat: (body: { startDate: string; endDate: string; groupBy?: string | null }, reqId?: string) =>
    request<ExportResult>(SERVICE.RECON, '/trade-stat/export/v1', body, { reqId }),
}

/* ================================================================ 审计日志 */

export const auditApi = {
  /** I-AUDIT-001 审计日志查询（后端不接收 actionType，动作类型在前端过滤） */
  query: (body: {
    startTime: string
    endTime: string
    pageNo?: number
    pageSize?: number
    bizDomain?: string | null
    bizNo?: string | null
  }) => request<AuditQueryResult>(SERVICE.AUDIT, '/audit-log/query/v1', body),

  /** I-AUDIT-002 审计日志导出 */
  export: (
    body: { startTime: string; endTime: string; bizDomain?: string | null; bizNo?: string | null },
    reqId?: string,
  ) => request<ExportResult>(SERVICE.AUDIT, '/audit-log/export/v1', body, { reqId }),
}
