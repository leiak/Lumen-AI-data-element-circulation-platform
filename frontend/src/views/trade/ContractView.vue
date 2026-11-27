<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">交易合同</h2>
        <p class="decp-page-desc">I-CONT-001 合同创建 / I-CONT-002 合同签署（甲乙双方分别签署）</p>
      </div>
      <el-button type="success" @click="openAdd">创建合同</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      合同金额须与订单金额一致（091124），失效日期不得早于生效日期（091122）。
      订单金额达到 10 万元时，交付前合同必须双方签署完成（091121）。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>合同</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('contract')">清空</el-button>
      </div>

      <el-table :data="contractRows" border stripe>
        <el-table-column prop="contractNo" label="合同号" width="150" />
        <el-table-column prop="orderNo" label="订单号" width="140" />
        <el-table-column label="合同金额" width="130">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.contractAmount) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="effectiveDate" label="生效日期" width="110" />
        <el-table-column prop="expireDate" label="失效日期" width="110" />
        <el-table-column label="签署" width="140">
          <template #default="{ row }">
            <el-tag size="small" :type="row.signAFlag === '1' ? 'success' : 'info'">
              需方{{ row.signAFlag === '1' ? '已签' : '未签' }}
            </el-tag>
            <el-tag size="small" :type="row.signBFlag === '1' ? 'success' : 'info'" style="margin-left: 4px">
              供方{{ row.signBFlag === '1' ? '已签' : '未签' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(CONTRACT_STATUS, row.status).type">
              {{ meta(CONTRACT_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="160" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openSign(row, 'A')">需方签署</el-button>
            <el-button link type="primary" @click="openSign(row, 'B')">供方签署</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!contractRows.length" description="本机暂无合同" :image-size="80" />
    </div>

    <!-- 创建合同 -->
    <el-dialog v-model="addVisible" title="创建合同" width="480px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="订单号" prop="orderNo">
          <el-select
            v-model="addForm.orderNo"
            filterable
            allow-create
            default-first-option
            placeholder="选择或输入订单号"
            style="width: 100%"
          >
            <el-option
              v-for="r in orderOptions"
              :key="r.orderNo"
              :label="`${r.orderNo}（${money(r.totalAmount)}）`"
              :value="r.orderNo"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="合同金额" prop="contractAmount">
          <el-input v-model="addForm.contractAmount" placeholder="须与订单金额一致" />
        </el-form-item>
        <el-form-item label="生效日期" prop="effectiveDate">
          <el-date-picker v-model="addForm.effectiveDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="失效日期" prop="expireDate">
          <el-date-picker v-model="addForm.expireDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="币种">
          <el-select v-model="addForm.currency" style="width: 100%">
            <el-option label="人民币" value="CNY" />
          </el-select>
        </el-form-item>
        <el-form-item label="合同文件路径">
          <el-input v-model="addForm.contractFilePath" maxlength="500" placeholder="可选" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 签署 -->
    <el-dialog v-model="signVisible" title="合同签署" width="440px">
      <el-form label-width="100px">
        <el-form-item label="合同号">
          <span class="decp-mono">{{ signForm.contractNo }}</span>
        </el-form-item>
        <el-form-item label="签署方">
          <el-radio-group v-model="signForm.signSide">
            <el-radio value="A">甲方（需方）</el-radio>
            <el-radio value="B">乙方（供方）</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="签署时间">
          <el-date-picker
            v-model="signForm.signTime"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            placeholder="留空取当前时间"
          />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="signVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitSign">提交签署</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { tradeApi } from '@/api'
import { useRecordsStore } from '@/stores/records'
import { CONTRACT_STATUS, meta, money, newReqId } from '@/utils/format'

const records = useRecordsStore()
const submitting = ref(false)

const contractRows = computed(() =>
  records.list('contract').map((r) => ({
    ...r,
    contractNo: String(r.contractNo ?? r.id),
    orderNo: String(r.orderNo ?? ''),
    contractAmount: String(r.contractAmount ?? '0'),
    effectiveDate: String(r.effectiveDate ?? ''),
    expireDate: String(r.expireDate ?? ''),
    signAFlag: String(r.signAFlag ?? '0'),
    signBFlag: String(r.signBFlag ?? '0'),
    status: String(r.status ?? ''),
  })),
)

/** 可用于创建合同的订单（本机台账）。 */
const orderOptions = computed(() =>
  records.list('order').map((r) => ({
    orderNo: String(r.orderNo ?? ''),
    totalAmount: String(r.totalAmount ?? '0'),
  })),
)

/* ------------------------------------------------------------- 创建 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({
  orderNo: '',
  contractAmount: '',
  effectiveDate: '',
  expireDate: '',
  currency: 'CNY',
  contractFilePath: '',
})

const addRules: FormRules = {
  orderNo: [{ required: true, message: '请输入订单号', trigger: 'change' }],
  contractAmount: [{ required: true, message: '请输入合同金额', trigger: 'blur' }],
  effectiveDate: [{ required: true, message: '请选择生效日期', trigger: 'change' }],
  expireDate: [{ required: true, message: '请选择失效日期', trigger: 'change' }],
}

function openAdd(): void {
  Object.assign(addForm, {
    orderNo: '',
    contractAmount: '',
    effectiveDate: '',
    expireDate: '',
    currency: 'CNY',
    contractFilePath: '',
  })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await tradeApi.addContract(
      {
        orderNo: addForm.orderNo,
        contractAmount: addForm.contractAmount,
        effectiveDate: addForm.effectiveDate,
        expireDate: addForm.expireDate,
        currency: addForm.currency,
        contractFilePath: addForm.contractFilePath || null,
      },
      newReqId(),
    )
    records.put({
      id: res.contractNo,
      domain: 'contract',
      title: res.contractNo,
      contractNo: res.contractNo,
      orderNo: res.orderNo,
      contractAmount: res.contractAmount,
      effectiveDate: res.effectiveDate,
      expireDate: res.expireDate,
      signAFlag: res.signAFlag,
      signBFlag: res.signBFlag,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`合同创建成功：${res.contractNo}`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 签署 */

const signVisible = ref(false)
const signForm = reactive({ contractNo: '', signSide: 'A', signTime: '' })

function openSign(row: Record<string, unknown>, side: 'A' | 'B'): void {
  Object.assign(signForm, {
    contractNo: String(row.contractNo ?? ''),
    signSide: side,
    signTime: '',
  })
  signVisible.value = true
}

async function submitSign(): Promise<void> {
  submitting.value = true
  try {
    const res = await tradeApi.commitContract(
      {
        contractNo: signForm.contractNo,
        signSide: signForm.signSide,
        signTime: signForm.signTime || null,
      },
      newReqId(),
    )
    records.patch('contract', signForm.contractNo, {
      status: res.status,
      signAFlag: res.signAFlag,
      signBFlag: res.signBFlag,
      ts: Date.now(),
    })
    ElMessage.success(`签署完成，合同状态 ${res.status}`)
    signVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
