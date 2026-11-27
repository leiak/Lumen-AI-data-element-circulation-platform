<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">分级脱敏策略</h2>
        <p class="decp-page-desc">
          I-PROD-008 分级策略新增 / I-PROD-009 分级策略修改（启用须合规岗确认）
        </p>
      </div>
      <el-button type="success" @click="openAdd">新增策略</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      策略状态置为「生效」时须由合规审查员（COMP_OFFICER）或系统管理员操作；
      同一分级不允许存在生效期重叠的两条策略。后端暂无策略查询接口，下表为本机留痕。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>策略清单</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('gradePolicy')">清空</el-button>
      </div>

      <el-table :data="policyRows" border stripe>
        <el-table-column prop="policyCode" label="策略编码" width="130" />
        <el-table-column label="分级" width="90">
          <template #default="{ row }">{{ meta(GRADE, row.grade).label }}</template>
        </el-table-column>
        <el-table-column prop="maskRule" label="脱敏规则" min-width="220" show-overflow-tooltip />
        <el-table-column prop="deliveryModeLimit" label="交付方式限制" width="120">
          <template #default="{ row }">{{ row.deliveryModeLimit ?? 'ALL' }}</template>
        </el-table-column>
        <el-table-column prop="approvalRequired" label="额外审批" width="90">
          <template #default="{ row }">{{ row.approvalRequired === '1' ? '需要' : '不需要' }}</template>
        </el-table-column>
        <el-table-column prop="effectiveDate" label="生效日期" width="110" />
        <el-table-column prop="expireDate" label="失效日期" width="110" />
        <el-table-column prop="policyStatus" label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.policyStatus === 'ACTIVE' ? 'success' : 'info'">
              {{ row.policyStatus === 'ACTIVE' ? '生效' : row.policyStatus === 'DRAFT' ? '草稿' : row.policyStatus }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openUpdate(row)">修改</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!policyRows.length" description="本机暂无策略记录" :image-size="80" />
    </div>

    <!-- 新增策略 -->
    <el-dialog v-model="addVisible" title="新增分级策略" width="520px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="120px">
        <el-form-item label="策略编码">
          <el-input v-model="addForm.policyCode" maxlength="30" placeholder="留空由系统生成" />
        </el-form-item>
        <el-form-item label="数据分级" prop="grade">
          <el-select v-model="addForm.grade" style="width: 100%">
            <el-option v-for="(m, code) in GRADE" :key="code" :label="m.label" :value="code" />
          </el-select>
        </el-form-item>
        <el-form-item label="脱敏规则" prop="maskRule">
          <el-input v-model="addForm.maskRule" type="textarea" :rows="3" maxlength="1000" />
        </el-form-item>
        <el-form-item label="交付方式限制" prop="deliveryModeLimit">
          <el-select v-model="addForm.deliveryModeLimit" style="width: 100%">
            <el-option label="不限" value="ALL" />
            <el-option label="仅接口交付" value="API" />
            <el-option label="仅文件交付" value="FILE" />
          </el-select>
        </el-form-item>
        <el-form-item label="额外审批">
          <el-radio-group v-model="addForm.approvalRequired">
            <el-radio value="0">不需要</el-radio>
            <el-radio value="1">需要</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="生效日期" prop="effectiveDate">
          <el-date-picker v-model="addForm.effectiveDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="失效日期" prop="expireDate">
          <el-date-picker v-model="addForm.expireDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="策略状态" prop="status">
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

    <!-- 修改策略 -->
    <el-dialog v-model="updateVisible" title="修改分级策略" width="520px">
      <el-form ref="updateRef" :model="updateForm" :rules="updateRules" label-width="120px">
        <el-form-item label="策略编码">
          <span class="decp-mono">{{ updateForm.policyCode }}</span>
        </el-form-item>
        <el-form-item label="脱敏规则">
          <el-input v-model="updateForm.maskRule" type="textarea" :rows="3" maxlength="1000" />
        </el-form-item>
        <el-form-item label="交付方式限制">
          <el-select v-model="updateForm.deliveryModeLimit" style="width: 100%">
            <el-option label="不限" value="ALL" />
            <el-option label="仅接口交付" value="API" />
            <el-option label="仅文件交付" value="FILE" />
          </el-select>
        </el-form-item>
        <el-form-item label="额外审批">
          <el-radio-group v-model="updateForm.approvalRequired">
            <el-radio value="0">不需要</el-radio>
            <el-radio value="1">需要</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="生效日期">
          <el-date-picker v-model="updateForm.effectiveDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="失效日期">
          <el-date-picker v-model="updateForm.expireDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="策略状态">
          <el-select v-model="updateForm.status" style="width: 100%">
            <el-option label="草稿" value="DRAFT" />
            <el-option label="生效" value="ACTIVE" />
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
import { productApi } from '@/api'
import { useRecordsStore } from '@/stores/records'
import { GRADE, meta, newReqId } from '@/utils/format'

const records = useRecordsStore()
const submitting = ref(false)

const policyRows = computed(() =>
  records.list('gradePolicy').map((r) => ({
    ...r,
    policyCode: String(r.policyCode ?? r.id),
    grade: String(r.grade ?? ''),
    maskRule: String(r.maskRule ?? ''),
    deliveryModeLimit: String(r.deliveryModeLimit ?? 'ALL'),
    approvalRequired: String(r.approvalRequired ?? '0'),
    effectiveDate: String(r.effectiveDate ?? ''),
    expireDate: String(r.expireDate ?? ''),
    policyStatus: String(r.policyStatus ?? 'DRAFT'),
  })),
)

/* ------------------------------------------------------------- 新增 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({
  policyCode: '',
  grade: 'L1',
  maskRule: '',
  deliveryModeLimit: 'ALL',
  approvalRequired: '0',
  effectiveDate: '',
  expireDate: '',
  status: 'DRAFT',
})

const addRules: FormRules = {
  grade: [{ required: true, message: '请选择分级', trigger: 'change' }],
  maskRule: [{ required: true, message: '请填写脱敏规则', trigger: 'blur' }],
  deliveryModeLimit: [{ required: true, message: '请选择交付方式限制', trigger: 'change' }],
  effectiveDate: [{ required: true, message: '请选择生效日期', trigger: 'change' }],
  expireDate: [{ required: true, message: '请选择失效日期', trigger: 'change' }],
  status: [{ required: true, message: '请选择状态', trigger: 'change' }],
}

function openAdd(): void {
  Object.assign(addForm, {
    policyCode: '',
    grade: 'L1',
    maskRule: '',
    deliveryModeLimit: 'ALL',
    approvalRequired: '0',
    effectiveDate: '',
    expireDate: '',
    status: 'DRAFT',
  })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await productApi.addGradePolicy(
      {
        policyCode: addForm.policyCode || null,
        grade: addForm.grade,
        maskRule: addForm.maskRule,
        deliveryModeLimit: addForm.deliveryModeLimit,
        approvalRequired: addForm.approvalRequired,
        effectiveDate: addForm.effectiveDate,
        expireDate: addForm.expireDate,
        status: addForm.status,
      },
      newReqId(),
    )
    records.put({
      id: res.policyCode,
      domain: 'gradePolicy',
      title: res.policyCode,
      policyCode: res.policyCode,
      grade: addForm.grade,
      maskRule: addForm.maskRule,
      deliveryModeLimit: addForm.deliveryModeLimit,
      approvalRequired: addForm.approvalRequired,
      effectiveDate: addForm.effectiveDate,
      expireDate: addForm.expireDate,
      policyStatus: res.policyStatus,
      ts: Date.now(),
    })
    ElMessage.success(`策略新增成功：${res.policyCode}`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 修改 */

const updateVisible = ref(false)
const updateRef = ref<FormInstance>()
const updateForm = reactive({
  policyCode: '',
  maskRule: '',
  deliveryModeLimit: 'ALL',
  approvalRequired: '0',
  effectiveDate: '',
  expireDate: '',
  status: 'DRAFT',
})

const updateRules: FormRules = {
  policyCode: [{ required: true, message: '请输入策略编码', trigger: 'blur' }],
}

function openUpdate(row: Record<string, unknown>): void {
  Object.assign(updateForm, {
    policyCode: String(row.policyCode ?? ''),
    maskRule: String(row.maskRule ?? ''),
    deliveryModeLimit: String(row.deliveryModeLimit ?? 'ALL'),
    approvalRequired: String(row.approvalRequired ?? '0'),
    effectiveDate: String(row.effectiveDate ?? ''),
    expireDate: String(row.expireDate ?? ''),
    status: String(row.policyStatus ?? 'DRAFT'),
  })
  updateVisible.value = true
}

async function submitUpdate(): Promise<void> {
  if (!updateRef.value) return
  const ok = await updateRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await productApi.updateGradePolicy(
      {
        policyCode: updateForm.policyCode,
        maskRule: updateForm.maskRule || null,
        deliveryModeLimit: updateForm.deliveryModeLimit,
        approvalRequired: updateForm.approvalRequired,
        effectiveDate: updateForm.effectiveDate || null,
        expireDate: updateForm.expireDate || null,
        status: updateForm.status,
      },
      newReqId(),
    )
    records.patch('gradePolicy', updateForm.policyCode, {
      maskRule: updateForm.maskRule,
      deliveryModeLimit: updateForm.deliveryModeLimit,
      approvalRequired: updateForm.approvalRequired,
      effectiveDate: updateForm.effectiveDate,
      expireDate: updateForm.expireDate,
      policyStatus: res.policyStatus,
      ts: Date.now(),
    })
    ElMessage.success('策略修改成功')
    updateVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
