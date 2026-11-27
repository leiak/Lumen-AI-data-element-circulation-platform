import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import {
  SERVICE,
  type Session,
  clearSession,
  loadSession,
  request,
  saveSession,
} from '@/api/http'

/**
 * 会话与身份。
 *
 * 角色矩阵（后端 require_roles 强制，前端据此隐藏入口，但后端始终是最终裁判）：
 * SYS_ADMIN 系统管理员 / COMP_OFFICER 合规审查员 / FIN_STAFF 财务经办 /
 * FIN_MGR 财务复核 / OPS_MGR 运营管理员 / AUDIT_VIEWER 审计查看员 /
 * SUPPLIER_STAFF 供方业务员 / BUYER_STAFF 需方业务员
 */
export const ROLES = [
  'SYS_ADMIN',
  'COMP_OFFICER',
  'FIN_STAFF',
  'FIN_MGR',
  'OPS_MGR',
  'AUDIT_VIEWER',
  'SUPPLIER_STAFF',
  'BUYER_STAFF',
] as const

export type RoleCode = (typeof ROLES)[number]

export const ROLE_LABEL: Record<RoleCode, string> = {
  SYS_ADMIN: '系统管理员',
  COMP_OFFICER: '合规审查员',
  FIN_STAFF: '财务经办',
  FIN_MGR: '财务复核',
  OPS_MGR: '运营管理员',
  AUDIT_VIEWER: '审计查看员',
  SUPPLIER_STAFF: '供方业务员',
  BUYER_STAFF: '需方业务员',
}

interface LoginResult extends Session {
  accessToken: string
  refreshToken: string
  expiresIn: number
  userNo: string
  orgNo: string
  roleCode: string
  pwdExpireFlag?: string
}

export const useAuthStore = defineStore('auth', () => {
  const session = ref<Session | null>(loadSession())
  const roleCode = computed(() => session.value?.roleCode ?? '')
  const userNo = computed(() => session.value?.userNo ?? '')
  const orgNo = computed(() => session.value?.orgNo ?? '')
  const isLogin = computed(() => !!session.value?.accessToken)
  const roleLabel = computed(
    () => ROLE_LABEL[roleCode.value as RoleCode] ?? roleCode.value,
  )

  function hasRole(...roles: string[]): boolean {
    return !!roleCode.value && roles.includes(roleCode.value)
  }

  async function login(userNoValue: string, password: string): Promise<LoginResult> {
    const data = await request<LoginResult>(
      SERVICE.USER_ORG,
      '/token/apply/v1',
      { userNo: userNoValue, password },
      { silent: true },
    )
    session.value = data
    saveSession(data)
    return data
  }

  function logout(): void {
    session.value = null
    clearSession()
  }

  return { session, roleCode, userNo, orgNo, isLogin, roleLabel, hasRole, login, logout }
})
