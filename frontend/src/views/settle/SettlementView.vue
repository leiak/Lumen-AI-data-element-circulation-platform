<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">结算单</h2>
        <p class="decp-page-desc">
          I-SETTLE-001 生成 / I-SETTLE-002 分账执行 / I-SETTLE-003 复核 / I-SETTLE-004 付账
        </p>
      </div>
      <el-button v-if="canPrepare" type="success" @click="openAdd">生成结算单</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      结算须以「已确认」的交付凭证为依据（030001）；分账执行需存在生效中的分账规则；
      付账前必须已生成全部分账明细且金额守恒（030005）；制单人不能是复核人（030004）。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>结算单</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('settlement')">清空</el-button>
      </div>

      <el-table :data="settlementRows" border stripe>
        <el-table-column prop="settleNo" label="结算单号" width="150" />
        <el-table-column prop="orderNo" label="订单号" width="140" />
        <el-table-column prop="voucherNo" label="交付凭证" width="150" />
        <el-table-column label="结算金额" width="130">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.totalAmount) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="settleDate" label="结算日期" width="110" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(SETTLEMENT_STATUS, row.status).type">
              {{ meta(SETTLEMENT_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button v-if="canPrepare" link type="primary" @click="openSplit(row)">分账</el-button>
            <el-button v-if="canAudit" link type="warning" @click="openAudit(row)">复核</el-button>
            <el-button v-if="canCommit" link type="success" @click="commit(row)">付账</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!settlementRows.length" description="本机暂无结算单" :image-size="80" />
    </div>

    <!-- 生成结算单 -->
    <el-dialog v-model="addVisible" title="生成结算单" width="460px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="交付凭证" prop="voucherNo">
          <el-select
            v-model="addForm.voucherNo"
            filterable
            allow-create
            default-first-option
            placeholder="选择已确认的交付凭证"
            style="width: 100%"
          >
            <el-option
              v-for="r in confirmedVouchers"
              :key="r.voucherNo"
              :label="`${r.voucherNo}（${r.orderNo}）`"
              :value="r.voucherNo"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="订单号" prop="orderNo">
          <el-input v-model="addForm.orderNo" placeholder="须与交付凭证对应" />
        </el-form-item>
        <el-form-item label="结算日期">
          <el-date-picker v-model="addForm.settleDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 复核 -->
    <el-dialog v-model="auditVisible" title="结算复核" width="460px">
      <el-form label-width="100px">
        <el-form-item label="结算单号">
          <span class="decp-mono">{{ auditForm.settleNo }}</span>
        </el-form-item>
        <el-form-item label="复核结论" required>
          <el-radio-group v-model="auditForm.auditResult">
            <el-radio value="APPROVED">通过</el-radio>
            <el-radio value="REJECTED">驳回</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="auditForm.auditResult === 'REJECTED'" label="拒绝原因" required>
          <el-input v-model="auditForm.rejectReason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="auditVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAudit">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { settlementApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useRecordsStore } from '@/stores/records'
import { SETTLEMENT_STATUS, meta, money, newReqId } from '@/utils/format'

const auth = useAuthStore()
const records = useRecordsStore()
const submitting = ref(false)

const canPrepare = computed(() => auth.hasRole('FIN_STAFF'))
const canAudit = computed(() => auth.hasRole('FIN_MGR'))
const canCommit = computed(() => auth.hasRole('FIN_STAFF') || auth.hasRole('FIN_MGR'))

const settlementRows = computed(() =>
  records.list('settlement').map((r) => ({
    ...r,
    settleNo: String(r.settleNo ?? r.id),
    orderNo: String(r.orderNo ?? ''),
    voucherNo: String(r.voucherNo ?? ''),
    totalAmount: String(r.totalAmount ?? '0'),
    settleDate: String(r.settleDate ?? ''),
    status: String(r.status ?? ''),
  })),
)

const confirmedVouchers = computed(() =>
  records
    .list('delivery')
    .filter((r) => r.status === 'CONFIRMED')
    .map((r) => ({ voucherNo: String(r.voucherNo ?? ''), orderNo: String(r.orderNo ?? '') })),
)

/* ------------------------------------------------------------- 生成 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({ voucherNo: '', orderNo: '', settleDate: '' })

const addRules: FormRules = {
  voucherNo: [{ required: true, message: '请选择交付凭证', trigger: 'change' }],
  orderNo: [{ required: true, message: '请输入订单号', trigger: 'blur' }],
}

function openAdd(): void {
  Object.assign(addForm, { voucherNo: '', orderNo: '', settleDate: '' })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await settlementApi.add(
      {
        voucherNo: addForm.voucherNo,
        orderNo: addForm.orderNo,
        settleDate: addForm.settleDate || null,
      },
      newReqId(),
    )
    records.put({
      id: res.settleNo,
      domain: 'settlement',
      title: res.settleNo,
      settleNo: res.settleNo,
      orderNo: res.orderNo,
      voucherNo: addForm.voucherNo,
      totalAmount: res.totalAmount,
      settleDate: res.settleDate,
      preparedUser: res.preparedUser,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`结算单已生成：${res.settleNo}，金额 ${money(res.totalAmount)}`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 分账 */

async function openSplit(row: Record<string, unknown>): Promise<void> {
  submitting.value = true
  try {
    const res = await settlementApi.split({ settleNo: String(row.settleNo ?? '') }, newReqId())
    const details = (res.splitDetails ?? []).map((d) => ({
      payeeOrg: d.payeeOrg,
      payeeRole: d.payeeRole,
      ratio: d.ratio,
      amount: d.amount,
    }))
    records.patch('settlement', String(row.settleNo ?? ''), {
      status: res.settleStatus,
      splitDetails: details,
      ratioSum: res.ratioSum,
      ts: Date.now(),
    })
    ElMessage.success(
      `分账完成，比例合计 ${res.ratioSum}，共 ${details.length} 条明细：${details
        .map((d) => `${d.payeeOrg} ${d.ratio}`)
        .join('，')}`,
    )
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 复核 */

const auditVisible = ref(false)
const auditForm = reactive({ settleNo: '', auditResult: 'APPROVED', rejectReason: '' })

function openAudit(row: Record<string, unknown>): void {
  Object.assign(auditForm, {
    settleNo: String(row.settleNo ?? ''),
    auditResult: 'APPROVED',
    rejectReason: '',
  })
  auditVisible.value = true
}

async function submitAudit(): Promise<void> {
  if (auditForm.auditResult === 'REJECTED' && !auditForm.rejectReason.trim()) {
    ElMessage.warning('复核拒绝必须填写拒绝原因')
    return
  }
  submitting.value = true
  try {
    const res = await settlementApi.audit(
      {
        settleNo: auditForm.settleNo,
        auditResult: auditForm.auditResult,
        rejectReason: auditForm.auditResult === 'REJECTED' ? auditForm.rejectReason : null,
      },
      newReqId(),
    )
    records.patch('settlement', auditForm.settleNo, { status: res.status, ts: Date.now() })
    ElMessage.success(`复核完成，结算单 ${res.settleNo} 状态 ${res.status}`)
    auditVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 付账 */

async function commit(row: Record<string, unknown>): Promise<void> {
  submitting.value = true
  try {
    const res = await settlementApi.commit({ settleNo: String(row.settleNo ?? '') }, newReqId())
    records.patch('settlement', String(row.settleNo ?? ''), { status: res.status, ts: Date.now() })
    ElMessage.success(`付账完成，金额 ${money(res.amount)}`)
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
