<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">组织管理</h2>
        <p class="decp-page-desc">
          I-USER-003 组织新增 / I-USER-004 组织修改（后端暂无组织查询接口，下表按用户目录归集）
        </p>
      </div>
      <el-button type="success" @click="openAdd">新增组织</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      组织档案的服务端查询接口尚未实现，此处列表由用户目录（I-USER-002）按 orgCode 归集，
      仅反映在册成员，不代表组织全量档案。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <el-input
          v-model="keyword"
          placeholder="组织编码"
          clearable
          style="width: 200px"
          @keyup.enter="load"
        />
        <el-button type="primary" @click="load">刷新</el-button>
      </div>

      <el-table v-loading="loading" :data="rows" border stripe>
        <el-table-column prop="orgCode" label="组织编码" width="140" />
        <el-table-column prop="orgName" label="组织名称" min-width="200" />
        <el-table-column prop="orgType" label="组织类型" width="110">
          <template #default="{ row }">
            <el-tag size="small">{{ meta(ORG_TYPE, row.orgType).label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="memberCount" label="在册成员" width="100" />
        <el-table-column prop="activeCount" label="正常成员" width="100" />
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openUpdate(row)">修改</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 新增组织 -->
    <el-dialog v-model="addVisible" title="新增组织" width="480px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="组织编码" prop="orgCode">
          <el-input v-model="addForm.orgCode" maxlength="20" placeholder="如 000004" />
        </el-form-item>
        <el-form-item label="组织名称" prop="orgName">
          <el-input v-model="addForm.orgName" maxlength="200" />
        </el-form-item>
        <el-form-item label="组织类型" prop="orgType">
          <el-select v-model="addForm.orgType" style="width: 100%">
            <el-option label="供方" value="SUPPLIER" />
            <el-option label="需方" value="BUYER" />
            <el-option label="运营方" value="OPERATOR" />
          </el-select>
        </el-form-item>
        <el-form-item label="上级组织">
          <el-select v-model="addForm.parentOrgCode" clearable style="width: 100%">
            <el-option v-for="r in rows" :key="r.orgCode" :label="`${r.orgCode} ${r.orgName}`" :value="r.orgCode" />
          </el-select>
        </el-form-item>
        <el-form-item label="统一社会信用代码">
          <el-input v-model="addForm.uscc" maxlength="18" />
        </el-form-item>
        <el-form-item label="联系手机">
          <el-input v-model="addForm.contactMobile" maxlength="11" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 修改组织 -->
    <el-dialog v-model="updateVisible" title="修改组织" width="460px">
      <el-form ref="updateRef" :model="updateForm" :rules="updateRules" label-width="100px">
        <el-form-item label="组织编码">
          <span class="decp-mono">{{ updateForm.orgCode }}</span>
        </el-form-item>
        <el-form-item label="操作" prop="action">
          <el-select v-model="updateForm.action" style="width: 100%">
            <el-option label="修改资料" value="UPDATE" />
            <el-option label="暂停（级联锁定成员）" value="SUSPEND" />
            <el-option label="恢复" value="ACTIVE" />
            <el-option label="失效（级联作废成员）" value="INVALID" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="updateForm.action === 'UPDATE'" label="组织名称">
          <el-input v-model="updateForm.orgName" maxlength="200" />
        </el-form-item>
        <el-form-item v-if="updateForm.action === 'UPDATE'" label="联系手机">
          <el-input v-model="updateForm.contactMobile" maxlength="11" />
        </el-form-item>
        <el-form-item label="变更原因">
          <el-input v-model="updateForm.reason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="updateVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitUpdate">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { userApi } from '@/api'
import { ORG_TYPE, meta, newReqId } from '@/utils/format'

interface OrgRow {
  orgCode: string
  orgName: string
  orgType: string
  memberCount: number
  activeCount: number
}

const rows = ref<OrgRow[]>([])
const loading = ref(false)
const keyword = ref('')

/** 组织名称/类型后端无查询接口，只能从已知编码推断；此处先回显编码。 */
async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await userApi.query({ pageNo: 1, pageSize: 100 })
    const grouped = new Map<string, OrgRow>()
    for (const u of res.list ?? []) {
      let row = grouped.get(u.orgCode)
      if (!row) {
        row = { orgCode: u.orgCode, orgName: u.orgCode, orgType: '', memberCount: 0, activeCount: 0 }
        grouped.set(u.orgCode, row)
      }
      row.memberCount += 1
      if (u.status === 'ACTIVE') row.activeCount += 1
    }
    const all = [...grouped.values()]
    rows.value = keyword.value
      ? all.filter((r) => r.orgCode.includes(keyword.value))
      : all
  } finally {
    loading.value = false
  }
}

onMounted(load)

/* ------------------------------------------------------------- 新增组织 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const submitting = ref(false)
const addForm = reactive({
  orgCode: '',
  orgName: '',
  orgType: 'SUPPLIER',
  parentOrgCode: '' as string | null,
  uscc: '',
  contactMobile: '',
})

const addRules: FormRules = {
  orgCode: [{ required: true, message: '请输入组织编码', trigger: 'blur' }],
  orgName: [{ required: true, message: '请输入组织名称', trigger: 'blur' }],
  orgType: [{ required: true, message: '请选择组织类型', trigger: 'change' }],
}

function openAdd(): void {
  Object.assign(addForm, {
    orgCode: '',
    orgName: '',
    orgType: 'SUPPLIER',
    parentOrgCode: null,
    uscc: '',
    contactMobile: '',
  })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    await userApi.addOrg(
      {
        orgCode: addForm.orgCode,
        orgName: addForm.orgName,
        orgType: addForm.orgType,
        parentOrgCode: addForm.parentOrgCode || null,
        uscc: addForm.uscc || null,
        contactMobile: addForm.contactMobile || null,
      },
      newReqId(),
    )
    ElMessage.success('组织新增成功')
    addVisible.value = false
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 修改组织 */

const updateVisible = ref(false)
const updateRef = ref<FormInstance>()
const updateForm = reactive({
  orgCode: '',
  action: 'UPDATE',
  orgName: '',
  contactMobile: '',
  reason: '',
})

const updateRules: FormRules = {
  action: [{ required: true, message: '请选择操作', trigger: 'change' }],
}

function openUpdate(row: OrgRow): void {
  Object.assign(updateForm, {
    orgCode: row.orgCode,
    action: 'UPDATE',
    orgName: row.orgName === row.orgCode ? '' : row.orgName,
    contactMobile: '',
    reason: '',
  })
  updateVisible.value = true
}

async function submitUpdate(): Promise<void> {
  if (!updateRef.value) return
  const ok = await updateRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await userApi.updateOrg(
      {
        orgCode: updateForm.orgCode,
        action: updateForm.action,
        orgName: updateForm.action === 'UPDATE' ? updateForm.orgName || null : null,
        contactMobile: updateForm.action === 'UPDATE' ? updateForm.contactMobile || null : null,
        reason: updateForm.reason || null,
      },
      newReqId(),
    )
    ElMessage.success(`操作成功，影响 ${res.affectedCount} 条`)
    updateVisible.value = false
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
