import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

/**
 * 路由与菜单。
 *
 * meta.roles 声明该页面允许的角色，与后端 require_roles 保持一致；
 * 前端据此隐藏入口，但真正的裁决权在后端（越权一律 010007 / 080002）。
 */
declare module 'vue-router' {
  interface RouteMeta {
    title?: string
    icon?: string
    roles?: string[]
    /** 菜单分组名，为空表示不在侧边栏显示。 */
    group?: string
  }
}

export const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue'),
    meta: { title: '登录' },
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    children: [
      {
        path: 'user',
        name: 'user',
        component: () => import('@/views/base/UserView.vue'),
        meta: { title: '用户管理', icon: 'User', group: '平台基座', roles: ['SYS_ADMIN', 'OPS_MGR', 'AUDIT_VIEWER'] },
      },
      {
        path: 'org',
        name: 'org',
        component: () => import('@/views/base/OrgView.vue'),
        meta: { title: '组织管理', icon: 'OfficeBuilding', group: '平台基座', roles: ['SYS_ADMIN'] },
      },
      {
        path: 'role',
        name: 'role',
        component: () => import('@/views/base/UserRoleView.vue'),
        meta: { title: '角色授权', icon: 'Key', group: '平台基座', roles: ['SYS_ADMIN'] },
      },
      {
        path: 'dict',
        name: 'dict',
        component: () => import('@/views/base/StdCodeView.vue'),
        meta: { title: '字典维护', icon: 'Collection', group: '平台基座', roles: ['SYS_ADMIN'] },
      },
      {
        path: 'compliance',
        name: 'compliance',
        component: () => import('@/views/base/ComplianceView.vue'),
        meta: { title: '合规审查', icon: 'Stamp', group: '平台基座', roles: ['COMP_OFFICER', 'SUPPLIER_STAFF'] },
      },
      {
        path: 'audit',
        name: 'audit',
        component: () => import('@/views/base/AuditLogView.vue'),
        meta: { title: '审计日志', icon: 'Document', group: '平台基座', roles: ['AUDIT_VIEWER'] },
      },

      {
        path: 'product/catalog',
        name: 'product-catalog',
        component: () => import('@/views/product/ProductCatalogView.vue'),
        meta: {
          title: '产品目录',
          icon: 'Files',
          group: '数据资产',
          roles: ['BUYER_STAFF', 'SUPPLIER_STAFF', 'OPS_MGR', 'SYS_ADMIN', 'AUDIT_VIEWER'],
        },
      },
      {
        path: 'product/register',
        name: 'product-register',
        component: () => import('@/views/product/ProductRegisterView.vue'),
        meta: { title: '产品登记', icon: 'EditPen', group: '数据资产', roles: ['SUPPLIER_STAFF', 'SYS_ADMIN'] },
      },
      {
        path: 'product/category',
        name: 'product-category',
        component: () => import('@/views/product/CategoryView.vue'),
        meta: { title: '分类管理', icon: 'Grid', group: '数据资产', roles: ['OPS_MGR', 'SYS_ADMIN'] },
      },
      {
        path: 'product/policy',
        name: 'product-policy',
        component: () => import('@/views/product/GradePolicyView.vue'),
        meta: {
          title: '分级脱敏策略',
          icon: 'Lock',
          group: '数据资产',
          roles: ['OPS_MGR', 'COMP_OFFICER', 'SYS_ADMIN'],
        },
      },

      {
        path: 'trade/listing',
        name: 'trade-listing',
        component: () => import('@/views/trade/ListingView.vue'),
        meta: { title: '挂牌管理', icon: 'Sell', group: '交易流通', roles: ['SUPPLIER_STAFF', 'OPS_MGR'] },
      },
      {
        path: 'trade/order',
        name: 'trade-order',
        component: () => import('@/views/trade/OrderView.vue'),
        meta: {
          title: '订单与支付',
          icon: 'ShoppingCart',
          group: '交易流通',
          roles: ['BUYER_STAFF', 'SUPPLIER_STAFF', 'OPS_MGR', 'SYS_ADMIN'],
        },
      },
      {
        path: 'trade/contract',
        name: 'trade-contract',
        component: () => import('@/views/trade/ContractView.vue'),
        meta: {
          title: '交易合同',
          icon: 'DocumentChecked',
          group: '交易流通',
          roles: ['BUYER_STAFF', 'SUPPLIER_STAFF', 'OPS_MGR', 'SYS_ADMIN'],
        },
      },
      {
        path: 'trade/delivery',
        name: 'trade-delivery',
        component: () => import('@/views/trade/DeliveryView.vue'),
        meta: {
          title: '数据交付',
          icon: 'Van',
          group: '交易流通',
          roles: ['SUPPLIER_STAFF', 'BUYER_STAFF', 'OPS_MGR', 'SYS_ADMIN', 'AUDIT_VIEWER'],
        },
      },

      {
        path: 'settle/settlement',
        name: 'settle-settlement',
        component: () => import('@/views/settle/SettlementView.vue'),
        meta: {
          title: '结算单',
          icon: 'Money',
          group: '结算财务',
          roles: ['FIN_STAFF', 'FIN_MGR', 'SYS_ADMIN'],
        },
      },
      {
        path: 'settle/split-rule',
        name: 'settle-split-rule',
        component: () => import('@/views/settle/SplitRuleView.vue'),
        meta: { title: '分账规则', icon: 'PieChart', group: '结算财务', roles: ['FIN_MGR', 'SYS_ADMIN'] },
      },
      {
        path: 'settle/recon',
        name: 'settle-recon',
        component: () => import('@/views/settle/ReconView.vue'),
        meta: {
          title: '日终对账',
          icon: 'Histogram',
          group: '结算财务',
          roles: ['FIN_MGR', 'FIN_STAFF', 'OPS_MGR', 'AUDIT_VIEWER', 'SYS_ADMIN'],
        },
      },
      {
        path: 'settle/stat',
        name: 'settle-stat',
        component: () => import('@/views/settle/TradeStatView.vue'),
        meta: {
          title: '交易统计',
          icon: 'TrendCharts',
          group: '结算财务',
          roles: ['FIN_MGR', 'OPS_MGR', 'SYS_ADMIN'],
        },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { title: '页面不存在' },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

/** 各角色登录后的落地页（首页只做跳转，具体落点由角色决定）。 */
const LANDING: Record<string, string> = {
  SYS_ADMIN: '/user',
  OPS_MGR: '/product/catalog',
  COMP_OFFICER: '/compliance',
  FIN_STAFF: '/settle/settlement',
  FIN_MGR: '/settle/settlement',
  AUDIT_VIEWER: '/audit',
  SUPPLIER_STAFF: '/product/register',
  BUYER_STAFF: '/trade/order',
}

/** 取角色可访问的第一个页面：优先落地页，否则回退到菜单里的第一个有权页面。 */
function landingFor(roleCode: string): string {
  const layout = routes.find((r) => r.path === '/')
  const children = layout?.children ?? []
  const preferred = LANDING[roleCode]
  if (preferred && children.some((c) => '/' + c.path === preferred)) return preferred
  const first = children.find((c) => {
    const roles = c.meta?.roles ?? []
    return roles.length === 0 || roles.includes(roleCode)
  })
  return first ? '/' + first.path : '/login'
}

/** 登录态守卫：无会话或角色无权访问时跳登录 / 该角色的落地页。 */
router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.name === 'login') {
    return auth.isLogin ? landingFor(auth.roleCode) : true
  }
  if (!auth.isLogin) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  // 首页按角色分流，避免无权的角色陷入重定向循环
  if (to.path === '/') {
    return landingFor(auth.roleCode)
  }
  const allowed = to.meta.roles
  if (allowed?.length && !allowed.includes(auth.roleCode)) {
    return landingFor(auth.roleCode)
  }
  return true
})

export default router
