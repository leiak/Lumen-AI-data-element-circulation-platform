<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">数据交付</h2>
        <p class="decp-page-desc">
          I-DELIV-001 交付发起 / I-DELIV-002 交付完成 / I-DELIV-003 交付确认 / I-DELIV-004 下载
        </p>
      </div>
      <el-button v-if="canDeliver" type="success" @click="openAdd">发起交付</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      订单须为已支付状态（091131）；L3/L4 分级产品必须开启脱敏标识（maskFlag=1）；
      交付指纹须为 64 位 SHA-256（091133）。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>交付单</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('delivery')">清空</el-button>
      </div>

      <el-table :data="voucherRows" border stripe>
        <el-table-column prop="voucherNo" label="交付单号" width="150" />
        <el-table-column prop="orderNo" label="订单号" width="140" />
        <el-table-column prop="deliveryMode" label="交付方式" width="100">
          <template #default="{ row }">{{ DELIVERY_MODE[row.deliveryMode] ?? row.deliveryMode }}</template>
        </el-table-column>
        <el-table-column label="脱敏" width="80">
          <template #default="{ row }">
            <el-tag size="small" :type="row.maskFlag === '1' ? 'warning' : 'info'">
              {{ row.maskFlag === '1' ? '是' : '否' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="dataHash" label="交付指纹" min-width="150">
          <template #default="{ row }">
            <span class="decp-mono">{{ row.dataHash ? `${String(row.dataHash).slice(0, 16)}…` : '-' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(VOUCHER_STATUS, row.status).type">
              {{ meta(VOUCHER_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{ row }">
            <el-button v-if="canDeliver && row.status === 'DELIVERING'" link type="primary" @click="openCommit(row)">
              提交交付
            </el-button>
            <el-button v-if="canApprove && row.status === 'DELIVERING'" link type="primary" @click="openApprove(row)">
              需方确认
            </el-button>
            <el-button link type="success" @click="download(row)">下载</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!voucherRows.length" description="本机暂无交付单" :image-size="80" />
    </div>

    <!-- 发起交付 -->
    <el-dialog v-model="addVisible" title="发起交付" width="480px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="订单号" prop="orderNo">
          <el-select
            v-model="addForm.orderNo"
            filterable
            allow-create
            default-first-option
            placeholder="选择已支付的订单"
            style="width: 100%"
          >
            <el-option
              v-for="r in paidOrders"
              :key="r.orderNo"
              :label="`${r.orderNo}（${money(r.totalAmount)}）`"
              :value="r.orderNo"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="交付方式" prop="deliveryMode">
          <el-radio-group v-model="addForm.deliveryMode">
            <el-radio value="API">接口交付</el-radio>
            <el-radio value="FILE">文件交付</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="交付指纹">
          <el-input v-model="addForm.dataHash" maxlength="64" placeholder="可选，64 位 SHA-256" />
        </el-form-item>
        <el-form-item label="脱敏标识">
          <el-radio-group v-model="addForm.maskFlag">
            <el-radio value="1">脱敏</el-radio>
            <el-radio value="0">不脱敏</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 提交交付 -->
    <el-dialog v-model="commitVisible" title="提交交付完成" width="520px">
      <el-form label-width="100px">
        <el-form-item label="交付单号">
          <span class="decp-mono">{{ commitForm.voucherNo }}</span>
        </el-form-item>
        <el-form-item label="交付文件">
          <el-upload
            :auto-upload="false"
            :limit="1"
            :on-change="onFileChange"
            :on-remove="onFileRemove"
            accept="*"
          >
            <el-button>选择交付文件</el-button>
          </el-upload>
          <div v-if="pickedFile" class="decp-upload-result">
            已选择：<span class="decp-mono">{{ pickedFile.name }}</span>
            （{{ (pickedFile.size / 1024).toFixed(1) }} KB）
          </div>
          <div class="decp-hint-inline">
            选择文件后由服务端计算 SHA-256 指纹并入库；不传文件只登记指纹时，交付数据无法下载（030013）。
          </div>
        </el-form-item>
        <el-form-item label="交付指纹" required>
          <el-input
            v-model="commitForm.dataHash"
            maxlength="64"
            placeholder="64 位 SHA-256"
            :disabled="!!pickedFile"
          />
        </el-form-item>
        <el-form-item label="脱敏标识">
          <el-radio-group v-model="commitForm.maskFlag">
            <el-radio value="1">脱敏</el-radio>
            <el-radio value="0">不脱敏</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="commitVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCommit">提交</el-button>
      </template>
    </el-dialog>

    <!-- 交付确认 -->
    <el-dialog v-model="approveVisible" title="交付确认" width="440px">
      <el-form label-width="100px">
        <el-form-item label="交付单号">
          <span class="decp-mono">{{ approveForm.voucherNo }}</span>
        </el-form-item>
        <el-form-item label="确认备注">
          <el-input v-model="approveForm.remark" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="approveVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitApprove">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules, type UploadFile } from 'element-plus'
import { deliveryApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useRecordsStore } from '@/stores/records'
import { DELIVERY_MODE, VOUCHER_STATUS, meta, money, newReqId } from '@/utils/format'

const auth = useAuthStore()
const records = useRecordsStore()
const submitting = ref(false)

const canDeliver = computed(() => auth.hasRole('SUPPLIER_STAFF') || auth.hasRole('OPS_MGR'))
const canApprove = computed(() => auth.hasRole('BUYER_STAFF') || auth.hasRole('OPS_MGR'))

const voucherRows = computed(() =>
  records.list('delivery').map((r) => ({
    ...r,
    voucherNo: String(r.voucherNo ?? r.id),
    orderNo: String(r.orderNo ?? ''),
    deliveryMode: String(r.deliveryMode ?? ''),
    maskFlag: String(r.maskFlag ?? '0'),
    dataHash: String(r.dataHash ?? ''),
    status: String(r.status ?? ''),
  })),
)

const paidOrders = computed(() =>
  records
    .list('order')
    .filter((r) => r.status === 'PAID' || r.status === 'DELIVERING')
    .map((r) => ({
      orderNo: String(r.orderNo ?? ''),
      totalAmount: String(r.totalAmount ?? '0'),
    })),
)

/* ------------------------------------------------------------- 发起 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({
  orderNo: '',
  deliveryMode: 'API',
  dataHash: '',
  maskFlag: '0',
})

const addRules: FormRules = {
  orderNo: [{ required: true, message: '请选择订单', trigger: 'change' }],
  deliveryMode: [{ required: true, message: '请选择交付方式', trigger: 'change' }],
}

function openAdd(): void {
  Object.assign(addForm, { orderNo: '', deliveryMode: 'API', dataHash: '', maskFlag: '0' })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await deliveryApi.add(
      {
        orderNo: addForm.orderNo,
        deliveryMode: addForm.deliveryMode,
        dataHash: addForm.dataHash || null,
        maskFlag: addForm.maskFlag,
      },
      newReqId(),
    )
    records.put({
      id: res.voucherNo,
      domain: 'delivery',
      title: res.voucherNo,
      voucherNo: res.voucherNo,
      orderNo: res.orderNo,
      deliveryMode: res.deliveryMode,
      maskFlag: res.maskFlag,
      dataHash: res.dataHash ?? '',
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`交付单已创建：${res.voucherNo}`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 提交 */

const commitVisible = ref(false)
const commitForm = reactive({ voucherNo: '', dataHash: '', maskFlag: '0' })
const pickedFile = ref<File | null>(null)

function openCommit(row: Record<string, unknown>): void {
  Object.assign(commitForm, {
    voucherNo: String(row.voucherNo ?? ''),
    dataHash: String(row.dataHash ?? ''),
    maskFlag: String(row.maskFlag ?? '0'),
  })
  pickedFile.value = null
  commitVisible.value = true
}

function onFileChange(file: UploadFile): void {
  pickedFile.value = file.raw ?? null
}

function onFileRemove(): void {
  pickedFile.value = null
}

async function submitCommit(): Promise<void> {
  let dataHash = commitForm.dataHash.trim()
  submitting.value = true
  try {
    if (pickedFile.value) {
      // 交付文件入库：由服务端计算 SHA-256，指纹以服务端结果为准
      const up = await deliveryApi.upload(commitForm.voucherNo, pickedFile.value)
      dataHash = up.dataHash
      ElMessage.success(`交付文件已入库：${up.fileName}（${up.fileSize} 字节）`)
    }
    if (!/^[a-fA-F0-9]{64}$/.test(dataHash)) {
      ElMessage.warning('交付指纹须为 64 位十六进制 SHA-256')
      return
    }
    const res = await deliveryApi.commit(
      {
        voucherNo: commitForm.voucherNo,
        dataHash,
        maskFlag: commitForm.maskFlag,
      },
      newReqId(),
    )
    records.patch('delivery', commitForm.voucherNo, {
      dataHash: res.dataHash,
      maskFlag: res.maskFlag,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`交付已提交，交付单 ${res.voucherNo}`)
    commitVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 确认 */

const approveVisible = ref(false)
const approveForm = reactive({ voucherNo: '', remark: '' })

function openApprove(row: Record<string, unknown>): void {
  Object.assign(approveForm, { voucherNo: String(row.voucherNo ?? ''), remark: '' })
  approveVisible.value = true
}

async function submitApprove(): Promise<void> {
  submitting.value = true
  try {
    const res = await deliveryApi.approve(
      { voucherNo: approveForm.voucherNo, remark: approveForm.remark || null },
      newReqId(),
    )
    records.patch('delivery', approveForm.voucherNo, { status: res.status, ts: Date.now() })
    ElMessage.success(`交付已确认（${res.confirmType}），交付单 ${res.voucherNo}`)
    approveVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 下载 */

async function download(row: Record<string, unknown>): Promise<void> {
  const voucherNo = String(row.voucherNo ?? '')
  try {
    await deliveryApi.download(voucherNo)
    ElMessage.success('下载已发起')
  } catch (e) {
    ElMessage.error((e as Error).message)
  }
}
</script>
