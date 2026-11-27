<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">分账规则</h2>
        <p class="decp-page-desc">I-SETTLE-005 分账规则新增 / I-SETTLE-006 分账规则修改</p>
      </div>
      <el-button type="success" @click="openAdd">新增规则</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      供方与平台比例之和须为 1（030002）；同一期间只允许存在一条生效（ACTIVE）规则（030007）。
      后端暂无规则查询接口，下表为本工作台本机留痕。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>分账规则</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('splitRule')">清空</el-button>
      </div>

      <el-table :data="ruleRows" border stripe>
        <el-table-column prop="ruleCode" label="规则编码" width="130" />
        <el-table-column prop="ruleName" label="规则名称" min-width="160" />
        <el-table-column label="供方比例" width="100">
          <template #default="{ row }">{{ ratio(row.supplierRatio) }}</template>
        </el-table-column>
        <el-table-column label="平台比例" width="100">
          <template #default="{ row }">{{ ratio(row.platformRatio) }}</template>
        </el-table-column>
        <el-table-column prop="effectiveDate" label="生效日期" width="110" />
        <el-table-column prop="expireDate" label="到期日期" width="110" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.status === 'ACTIVE' ? 'success' : row.status === 'DRAFT' ? 'info' : 'danger'">
              {{ row.status === 'ACTIVE' ? '生效' : row.status === 'DRAFT' ? '草稿' : '失效' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="170" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openUpdate(row)">修改</el-button>
            <el-button link type="danger" @click="invalidate(row)">失效</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!ruleRows.length" description="本机暂无分账规则" :image-size="80" />
    </div>

    <!-- 新增规则 -->
    <el-dialog v-model="addVisible" title="新增分账规则" width="480px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="规则名称" prop="ruleName">
          <el-input v-model="addForm.ruleName" maxlength="100" />
        </el-form-item>
        <el-form-item label="供方比例" prop="supplierRatio">
          <el-input-number v-model="addForm.supplierRatio" :min="0" :max="1" :step="0.01" :precision="4" />
        </el-form-item>
        <el-form-item label="平台比例" prop="platformRatio">
          <el-input-number v-model="addForm.platformRatio" :min="0" :max="1" :step="0.01" :precision="4" />
        </el-form-item>
        <el-form-item label="生效日期" prop="effectiveDate">
          <el-date-picker v-model="addForm.effectiveDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="到期日期" prop="expireDate">
          <el-date-picker v-model="addForm.expireDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="状态" prop="status">
          <el-radio-group v-model="addForm.status">
            <el-radio value="DRAFT">草稿</el-radio>
            <el-radio value="ACTIVE">生效</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 修改规则 -->
    <el-dialog v-model="updateVisible" title="修改分账规则" width="480px">
      <el-form label-width="100px">
        <el-form-item label="规则编码">
          <span class="decp-mono">{{ updateForm.ruleCode }}</span>
        </el-form-item>
        <el-form-item label="规则名称">
          <el-input v-model="updateForm.ruleName" maxlength="100" />
        </el-form-item>
        <el-form-item label="供方比例">
          <el-input-number v-model="updateForm.supplierRatio" :min="0" :max="1" :step="0.01" :precision="4" />
        </el-form-item>
        <el-form-item label="平台比例">
          <el-input-number v-model="updateForm.platformRatio" :min="0" :max="1" :step="0.01" :precision="4" />
        </el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="updateForm.effectiveDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="到期日期">
          <el-date-picker v-model="updateForm.expireDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="updateForm.status" style="width: 100%">
            <el-option label="草稿" value="DRAFT" />
            <el-option label="生效" value="ACTIVE" />
            <el-option label="失效" value="INVALID" />
          </el-select>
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
import { computed, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { settlementApi } from '@/api'
import { useRecordsStore } from '@/stores/records'
import { newReqId, ratio, today } from '@/utils/format'

const records = useRecordsStore()
const submitting = ref(false)

const ruleRows = computed(() =>
  records.list('splitRule').map((r) => ({
    ...r,
    ruleCode: String(r.ruleCode ?? r.id),
    ruleName: String(r.ruleName ?? ''),
    supplierRatio: String(r.supplierRatio ?? '0'),
    platformRatio: String(r.platformRatio ?? '0'),
    effectiveDate: String(r.effectiveDate ?? ''),
    expireDate: String(r.expireDate ?? ''),
    status: String(r.status ?? 'DRAFT'),
  })),
)

/* ------------------------------------------------------------- 新增 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({
  ruleName: '',
  supplierRatio: 0.7,
  platformRatio: 0.3,
  effectiveDate: '',
  expireDate: '',
  status: 'ACTIVE',
})

const addRules: FormRules = {
  ruleName: [{ required: true, message: '请输入规则名称', trigger: 'blur' }],
  effectiveDate: [{ required: true, message: '请选择生效日期', trigger: 'change' }],
  expireDate: [{ required: true, message: '请选择到期日期', trigger: 'change' }],
  status: [{ required: true, message: '请选择状态', trigger: 'change' }],
}

function openAdd(): void {
  Object.assign(addForm, {
    ruleName: '',
    supplierRatio: 0.7,
    platformRatio: 0.3,
    effectiveDate: today(),
    expireDate: '',
    status: 'ACTIVE',
  })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  const sum = Number(addForm.supplierRatio) + Number(addForm.platformRatio)
  if (Math.abs(sum - 1) > 1e-6) {
    ElMessage.warning(`供方与平台比例之和须为 1，当前为 ${sum}`)
    return
  }
  submitting.value = true
  try {
    const res = await settlementApi.addSplitRule(
      {
        ruleName: addForm.ruleName,
        supplierRatio: addForm.supplierRatio,
        platformRatio: addForm.platformRatio,
        effectiveDate: addForm.effectiveDate,
        expireDate: addForm.expireDate,
        status: addForm.status,
      },
      newReqId(),
    )
    records.put({
      id: res.ruleCode,
      domain: 'splitRule',
      title: addForm.ruleName,
      ruleCode: res.ruleCode,
      ruleName: addForm.ruleName,
      supplierRatio: res.supplierRatio,
      platformRatio: res.platformRatio,
      effectiveDate: res.effectiveDate,
      expireDate: res.expireDate,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`分账规则新增成功：${res.ruleCode}`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 修改 */

const updateVisible = ref(false)
const updateForm = reactive({
  ruleCode: '',
  ruleName: '',
  supplierRatio: 0.7,
  platformRatio: 0.3,
  effectiveDate: '',
  expireDate: '',
  status: 'DRAFT',
})

function openUpdate(row: Record<string, unknown>): void {
  Object.assign(updateForm, {
    ruleCode: String(row.ruleCode ?? ''),
    ruleName: String(row.ruleName ?? ''),
    supplierRatio: Number(row.supplierRatio ?? 0),
    platformRatio: Number(row.platformRatio ?? 0),
    effectiveDate: String(row.effectiveDate ?? ''),
    expireDate: String(row.expireDate ?? ''),
    status: String(row.status ?? 'DRAFT'),
  })
  updateVisible.value = true
}

async function submitUpdate(): Promise<void> {
  const sum = Number(updateForm.supplierRatio) + Number(updateForm.platformRatio)
  if (Math.abs(sum - 1) > 1e-6) {
    ElMessage.warning(`供方与平台比例之和须为 1，当前为 ${sum}`)
    return
  }
  submitting.value = true
  try {
    const res = await settlementApi.updateSplitRule(
      {
        ruleCode: updateForm.ruleCode,
        action: 'UPDATE',
        ruleName: updateForm.ruleName || null,
        supplierRatio: updateForm.supplierRatio,
        platformRatio: updateForm.platformRatio,
        effectiveDate: updateForm.effectiveDate || null,
        expireDate: updateForm.expireDate || null,
        status: updateForm.status,
      },
      newReqId(),
    )
    records.patch('splitRule', updateForm.ruleCode, {
      ruleName: updateForm.ruleName,
      supplierRatio: res.supplierRatio,
      platformRatio: res.platformRatio,
      effectiveDate: res.effectiveDate,
      expireDate: res.expireDate,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success('分账规则修改成功')
    updateVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

async function invalidate(row: Record<string, unknown>): Promise<void> {
  submitting.value = true
  try {
    const res = await settlementApi.updateSplitRule(
      { ruleCode: String(row.ruleCode ?? ''), action: 'INVALID' },
      newReqId(),
    )
    records.patch('splitRule', String(row.ruleCode ?? ''), { status: res.status, ts: Date.now() })
    ElMessage.success(`规则 ${res.ruleCode} 已失效（保留备查）`)
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
