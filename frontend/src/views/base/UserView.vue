<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">用户管理</h2>
        <p class="decp-page-desc">I-USER-001 用户注册 / I-USER-002 用户查询</p>
      </div>
    </div>

    <div class="decp-card">
      <div class="decp-toolbar">
        <el-input
          v-model="query.userName"
          placeholder="用户姓名"
          clearable
          style="width: 180px"
          @keyup.enter="reload"
        />
        <el-input
          v-model="query.orgCode"
          placeholder="组织编码"
          clearable
          style="width: 160px"
          @keyup.enter="reload"
        />
        <el-select v-model="query.status" placeholder="状态" clearable style="width: 140px">
          <el-option label="正常" value="ACTIVE" />
          <el-option label="锁定" value="LOCKED" />
          <el-option label="作废" value="INVALID" />
        </el-select>
        <el-button type="primary" @click="reload">查询</el-button>
        <div class="grow" />
        <el-button v-if="auth.hasRole('SYS_ADMIN')" type="success" @click="openRegister">
          注册用户
        </el-button>
      </div>

      <el-table v-loading="loading" :data="rows" border stripe>
        <el-table-column prop="userNo" label="用户编号" width="150" />
        <el-table-column prop="userName" label="姓名" width="120" />
        <el-table-column label="用户类型" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(USER_TYPE, row.userType).type">
              {{ meta(USER_TYPE, row.userType).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="orgCode" label="所属组织" width="110" />
        <el-table-column prop="maskIdCard" label="证件号（脱敏）" width="160" />
        <el-table-column prop="maskMobile" label="手机号（脱敏）" width="140" />
        <el-table-column label="状态" width="90">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(USER_STATUS, row.status).type">
              {{ meta(USER_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="crtTime" label="创建时间" width="170" />
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button
              v-if="auth.hasRole('SYS_ADMIN')"
              link
              type="primary"
              @click="openGrant(row)"
            >
              授权
            </el-button>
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

    <!-- 注册用户 -->
    <el-dialog v-model="registerVisible" title="注册用户" width="480px">
      <el-form ref="registerRef" :model="registerForm" :rules="registerRules" label-width="90px">
        <el-form-item label="姓名" prop="userName">
          <el-input v-model="registerForm.userName" maxlength="50" />
        </el-form-item>
        <el-form-item label="证件号" prop="idCardNo">
          <el-input v-model="registerForm.idCardNo" maxlength="18" placeholder="18 位证件号" />
        </el-form-item>
        <el-form-item label="手机号" prop="mobile">
          <el-input v-model="registerForm.mobile" maxlength="11" />
        </el-form-item>
        <el-form-item label="组织编码" prop="orgCode">
          <el-input v-model="registerForm.orgCode" maxlength="20" placeholder="如 000001" />
        </el-form-item>
        <el-form-item label="初始密码" prop="password">
          <el-input
            v-model="registerForm.password"
            type="password"
            show-password
            placeholder="8~20 位，含大小写字母、数字与符号"
          />
        </el-form-item>
        <el-form-item label="邮箱">
          <el-input v-model="registerForm.email" maxlength="100" />
        </el-form-item>
        <el-form-item label="用户类型">
          <el-select v-model="registerForm.userType" style="width: 100%">
            <el-option label="内部员工" value="STAFF" />
            <el-option label="外部人员" value="EXTERNAL" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="registerVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitRegister">提交</el-button>
      </template>
    </el-dialog>

    <!-- 角色授权 -->
    <el-dialog v-model="grantVisible" title="角色授权" width="420px">
      <el-form label-width="90px">
        <el-form-item label="用户">
          <span class="decp-mono">{{ grantTarget?.userNo }} {{ grantTarget?.userName }}</span>
        </el-form-item>
        <el-form-item label="角色">
          <el-select v-model="grantForm.roleCode" style="width: 100%">
            <el-option v-for="r in roleOptions" :key="r.code" :label="r.label" :value="r.code" />
          </el-select>
        </el-form-item>
        <el-form-item label="组织编码">
          <el-input v-model="grantForm.orgCode" placeholder="缺省取用户所属组织" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="grantVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitGrant">授权</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { userApi } from '@/api'
import type { UserItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { USER_STATUS, USER_TYPE, meta, newReqId } from '@/utils/format'

const auth = useAuthStore()

const rows = ref<UserItem[]>([])
const loading = ref(false)
const totalCount = ref(0)
const pageNo = ref(1)
const pageSize = ref(20)

const query = reactive<{ userName: string; orgCode: string; status: string }>({
  userName: '',
  orgCode: '',
  status: '',
})

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await userApi.query({
      pageNo: pageNo.value,
      pageSize: pageSize.value,
      userName: query.userName || null,
      orgCode: query.orgCode || null,
      status: query.status || null,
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

/* ---------------------------------------------------------- 注册用户 */

const registerVisible = ref(false)
const registerRef = ref<FormInstance>()
const submitting = ref(false)
const registerForm = reactive({
  userName: '',
  idCardNo: '',
  mobile: '',
  orgCode: '',
  password: '',
  email: '',
  userType: 'STAFF',
})

const registerRules: FormRules = {
  userName: [{ required: true, message: '请输入姓名', trigger: 'blur' }],
  idCardNo: [{ required: true, message: '请输入证件号', trigger: 'blur' }],
  mobile: [{ required: true, message: '请输入手机号', trigger: 'blur' }],
  orgCode: [{ required: true, message: '请输入组织编码', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入初始密码', trigger: 'blur' },
    {
      validator: (_r, value: string, cb) => {
        if (!value) return cb()
        const ok =
          value.length >= 8 &&
          value.length <= 20 &&
          /[A-Z]/.test(value) &&
          /[a-z]/.test(value) &&
          /\d/.test(value) &&
          /[^A-Za-z0-9]/.test(value)
        cb(ok ? undefined : new Error('需 8~20 位且含大小写字母、数字与符号'))
      },
      trigger: 'blur',
    },
  ],
}

function openRegister(): void {
  Object.assign(registerForm, {
    userName: '',
    idCardNo: '',
    mobile: '',
    orgCode: auth.orgNo,
    password: '',
    email: '',
    userType: 'STAFF',
  })
  registerVisible.value = true
}

async function submitRegister(): Promise<void> {
  if (!registerRef.value) return
  const ok = await registerRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await userApi.add({ ...registerForm })
    ElMessage.success(`注册成功，用户编号 ${res.userNo}`)
    registerVisible.value = false
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ---------------------------------------------------------- 角色授权 */

const grantVisible = ref(false)
const grantTarget = ref<UserItem | null>(null)
const grantForm = reactive({ roleCode: '', orgCode: '' })

const roleOptions = [
  { code: 'SYS_ADMIN', label: '系统管理员' },
  { code: 'COMP_OFFICER', label: '合规审查员' },
  { code: 'FIN_STAFF', label: '财务经办' },
  { code: 'FIN_MGR', label: '财务复核' },
  { code: 'OPS_MGR', label: '运营管理员' },
  { code: 'AUDIT_VIEWER', label: '审计查看员' },
  { code: 'SUPPLIER_STAFF', label: '供方业务员' },
  { code: 'BUYER_STAFF', label: '需方业务员' },
]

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
</script>
