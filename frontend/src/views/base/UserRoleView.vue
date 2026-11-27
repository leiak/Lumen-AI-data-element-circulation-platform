<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">角色授权</h2>
        <p class="decp-page-desc">
          I-USER-005 角色授权 / I-USER-008 角色修改（角色互斥与数据范围由后端裁决）
        </p>
      </div>
      <el-button type="success" @click="openRole">维护角色定义</el-button>
    </div>

    <el-row :gutter="16">
      <el-col :span="14">
        <div class="decp-card">
          <div class="decp-toolbar">
            <el-input
              v-model="keyword"
              placeholder="用户编号 / 姓名"
              clearable
              style="width: 220px"
              @keyup.enter="load"
            />
            <el-button type="primary" @click="load">查询</el-button>
          </div>

          <el-table v-loading="loading" :data="rows" border stripe>
            <el-table-column prop="userNo" label="用户编号" width="150" />
            <el-table-column prop="userName" label="姓名" width="110" />
            <el-table-column prop="orgCode" label="组织" width="110" />
            <el-table-column label="状态" width="90">
              <template #default="{ row }">
                <el-tag size="small" :type="meta(USER_STATUS, row.status).type">
                  {{ meta(USER_STATUS, row.status).label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="90" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openGrant(row)">授权</el-button>
              </template>
            </el-table-column>
          </el-table>

          <div class="decp-pager">
            <el-pagination
              v-model:current-page="pageNo"
              v-model:page-size="pageSize"
              :total="totalCount"
              :page-sizes="[20, 50, 100]"
              layout="total, sizes, prev, pager, next"
              @current-change="load"
              @size-change="reload"
            />
          </div>
        </div>
      </el-col>

      <el-col :span="10">
        <div class="decp-card">
          <div class="decp-toolbar"><strong>内置角色</strong></div>
          <el-table :data="builtinRoles" border size="small">
            <el-table-column prop="code" label="角色编码" width="140" />
            <el-table-column prop="label" label="名称" />
            <el-table-column prop="scope" label="数据范围" width="90" />
            <el-table-column prop="desc" label="职责" min-width="200" />
          </el-table>
        </div>
      </el-col>
    </el-row>

    <!-- 角色授权 -->
    <el-dialog v-model="grantVisible" title="角色授权" width="440px">
      <el-form label-width="90px">
        <el-form-item label="用户">
          <span class="decp-mono">{{ grantTarget?.userNo }} {{ grantTarget?.userName }}</span>
        </el-form-item>
        <el-form-item label="角色" required>
          <el-select v-model="grantForm.roleCode" style="width: 100%">
            <el-option v-for="r in builtinRoles" :key="r.code" :label="`${r.label}（${r.code}）`" :value="r.code" />
          </el-select>
        </el-form-item>
        <el-form-item label="授权组织">
          <el-input v-model="grantForm.orgCode" placeholder="缺省取用户所属组织" />
        </el-form-item>
      </el-form>
      <el-alert type="warning" :closable="false" class="decp-hint">
        同一用户重复授予同一角色会返回 010005；与已授互斥角色冲突返回 010006。
      </el-alert>
      <template #footer>
        <el-button @click="grantVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitGrant">授权</el-button>
      </template>
    </el-dialog>

    <!-- 角色定义维护 -->
    <el-dialog v-model="roleVisible" title="维护角色定义" width="480px">
      <el-form ref="roleRef" :model="roleForm" :rules="roleRules" label-width="100px">
        <el-form-item label="操作" prop="action">
          <el-select v-model="roleForm.action" style="width: 100%">
            <el-option label="新建角色" value="CREATE" />
            <el-option label="修改角色" value="UPDATE" />
            <el-option label="失效角色" value="INVALID" />
          </el-select>
        </el-form-item>
        <el-form-item label="角色编码" prop="roleCode">
          <el-input v-model="roleForm.roleCode" maxlength="30" :disabled="roleForm.action === 'UPDATE'" />
        </el-form-item>
        <el-form-item v-if="roleForm.action !== 'INVALID'" label="角色名称">
          <el-input v-model="roleForm.roleName" maxlength="100" />
        </el-form-item>
        <el-form-item v-if="roleForm.action !== 'INVALID'" label="职责说明">
          <el-input v-model="roleForm.roleDesc" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
        <el-form-item v-if="roleForm.action !== 'INVALID'" label="互斥角色">
          <el-select v-model="roleForm.mutexRoleCode" clearable style="width: 100%">
            <el-option v-for="r in builtinRoles" :key="r.code" :label="r.label" :value="r.code" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="roleForm.action !== 'INVALID'" label="数据范围">
          <el-select v-model="roleForm.dataScope" style="width: 100%">
            <el-option label="全域" value="ALL" />
            <el-option label="本组织" value="ORG" />
            <el-option label="仅本人" value="SELF" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="roleVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitRole">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { userApi } from '@/api'
import type { UserItem } from '@/api/types'
import { USER_STATUS, meta, newReqId } from '@/utils/format'

const rows = ref<UserItem[]>([])
const loading = ref(false)
const totalCount = ref(0)
const pageNo = ref(1)
const pageSize = ref(20)
const keyword = ref('')

const builtinRoles = [
  { code: 'SYS_ADMIN', label: '系统管理员', scope: '全域', desc: '平台全量配置与运维' },
  { code: 'COMP_OFFICER', label: '合规审查员', scope: '全域', desc: '合规审查结论与分级策略' },
  { code: 'FIN_STAFF', label: '财务经办', scope: '本组织', desc: '结算单生成与分账执行' },
  { code: 'FIN_MGR', label: '财务复核', scope: '全域', desc: '结算复核、付账与日终对账' },
  { code: 'OPS_MGR', label: '运营管理员', scope: '全域', desc: '分类、策略、挂牌审核' },
  { code: 'AUDIT_VIEWER', label: '审计查看员', scope: '全域', desc: '审计日志查阅与导出' },
  { code: 'SUPPLIER_STAFF', label: '供方业务员', scope: '本组织', desc: '产品登记、挂牌与交付' },
  { code: 'BUYER_STAFF', label: '需方业务员', scope: '本组织', desc: '下单、支付与交付确认' },
]

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await userApi.query({
      pageNo: pageNo.value,
      pageSize: pageSize.value,
      userName: keyword.value || null,
    })
    rows.value = res.list ?? []
    totalCount.value = res.totalCount ?? 0
  } finally {
    loading.value = false
  }
}

function reload(): void {
  pageNo.value = 1
  void load()
}

onMounted(load)

/* ------------------------------------------------------------- 角色授权 */

const grantVisible = ref(false)
const grantTarget = ref<UserItem | null>(null)
const grantForm = reactive({ roleCode: '', orgCode: '' })
const submitting = ref(false)

function openGrant(row: UserItem): void {
  grantTarget.value = row
  grantForm.roleCode = ''
  grantForm.orgCode = row.orgCode
  grantVisible.value = true
}

async function submitGrant(): Promise<void> {
  if (!grantTarget.value) return
  if (!grantForm.roleCode) {
    ElMessage.warning('请选择角色')
    return
  }
  submitting.value = true
  try {
    await userApi.addUserRole(
      {
        userNo: grantTarget.value.userNo,
        roleCode: grantForm.roleCode,
        orgCode: grantForm.orgCode || null,
      },
      newReqId(),
    )
    ElMessage.success('授权成功')
    grantVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------- 角色定义维护 */

const roleVisible = ref(false)
const roleRef = ref<FormInstance>()
const roleForm = reactive({
  action: 'CREATE',
  roleCode: '',
  roleName: '',
  roleDesc: '',
  mutexRoleCode: '' as string | null,
  dataScope: 'ORG',
})

const roleRules: FormRules = {
  action: [{ required: true, message: '请选择操作', trigger: 'change' }],
  roleCode: [{ required: true, message: '请输入角色编码', trigger: 'blur' }],
}

function openRole(): void {
  Object.assign(roleForm, {
    action: 'CREATE',
    roleCode: '',
    roleName: '',
    roleDesc: '',
    mutexRoleCode: null,
    dataScope: 'ORG',
  })
  roleVisible.value = true
}

async function submitRole(): Promise<void> {
  if (!roleRef.value) return
  const ok = await roleRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await userApi.updateRole(
      {
        roleCode: roleForm.roleCode,
        action: roleForm.action,
        roleName: roleForm.roleName || null,
        roleDesc: roleForm.roleDesc || null,
        mutexRoleCode: roleForm.mutexRoleCode || null,
        dataScope: roleForm.dataScope || null,
      },
      newReqId(),
    )
    ElMessage.success(`操作成功，影响 ${res.affectedCount} 条`)
    roleVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
