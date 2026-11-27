<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">订单与支付</h2>
        <p class="decp-page-desc">
          I-ORDER-001 下单 / I-ORDER-002 取消退款 / I-ORDER-003 支付提交 / I-ORDER-004 渠道回调
        </p>
      </div>
      <el-button v-if="canOrder" type="success" @click="openAdd">创建订单</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      服务端计价，传入金额与挂牌价×数量不一致会被拒（091112）；禁止自买自卖（091113）。
      支付回调接口由渠道验签、不走本工作台令牌，此处提供「模拟渠道回调」用于跑通支付闭环。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>订单</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('order')">清空</el-button>
      </div>

      <el-table :data="orderRows" border stripe>
        <el-table-column prop="orderNo" label="订单号" width="140" />
        <el-table-column prop="listingNo" label="挂牌单号" width="140" />
        <el-table-column prop="quantity" label="数量" width="70" />
        <el-table-column label="订单金额" width="130">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.totalAmount) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="payChannel" label="支付渠道" width="100">
          <template #default="{ row }">{{ row.payChannel ? PAY_CHANNEL[row.payChannel] ?? row.payChannel : '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(ORDER_STATUS, row.status).type">
              {{ meta(ORDER_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="tsText" label="最近操作" width="170" />
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="{ row }">
            <el-button v-if="canOrder && row.status === 'PENDING_PAY'" link type="primary" @click="openPay(row)">
              支付
            </el-button>
            <el-button link type="warning" @click="openCallback(row)">渠道回调</el-button>
            <el-button v-if="canOrder && row.status === 'PENDING_PAY'" link type="danger" @click="openCancel(row)">
              取消
            </el-button>
            <el-button v-if="canOrder && row.status === 'PAID'" link type="danger" @click="openRefund(row)">
              退款
            </el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!orderRows.length" description="本机暂无订单" :image-size="80" />
    </div>

    <!-- 创建订单 -->
    <el-dialog v-model="addVisible" title="创建订单" width="460px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="挂牌单号" prop="listingNo">
          <el-select
            v-model="addForm.listingNo"
            filterable
            allow-create
            default-first-option
            placeholder="输入已审核通过的挂牌单号"
            style="width: 100%"
          >
            <el-option
              v-for="r in activeListings"
              :key="r.listingNo"
              :label="`${r.listingNo}（${r.price}）`"
              :value="r.listingNo"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="购买数量" prop="quantity">
          <el-input-number v-model="addForm.quantity" :min="1" :max="9999" />
        </el-form-item>
        <el-form-item label="支付渠道" prop="payChannel">
          <el-select v-model="addForm.payChannel" style="width: 100%">
            <el-option v-for="(label, code) in PAY_CHANNEL" :key="code" :label="label" :value="code" />
          </el-select>
        </el-form-item>
        <el-form-item label="订单金额">
          <el-input v-model="addForm.totalAmount" placeholder="留空由服务端按挂牌价计算" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 支付 -->
    <el-dialog v-model="payVisible" title="支付提交" width="440px">
      <el-form label-width="100px">
        <el-form-item label="订单号">
          <span class="decp-mono">{{ payForm.orderNo }}</span>
        </el-form-item>
        <el-form-item label="订单金额">
          <span class="decp-money">{{ money(payForm.amount) }}</span>
        </el-form-item>
        <el-form-item label="支付渠道" required>
          <el-select v-model="payForm.payChannel" style="width: 100%">
            <el-option v-for="(label, code) in PAY_CHANNEL" :key="code" :label="label" :value="code" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="payVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitPay">提交支付</el-button>
      </template>
    </el-dialog>

    <!-- 渠道回调 -->
    <el-dialog v-model="callbackVisible" title="模拟渠道支付回调" width="480px">
      <el-form ref="cbRef" :model="cbForm" :rules="cbRules" label-width="110px">
        <el-form-item label="订单号">
          <span class="decp-mono">{{ cbForm.orderNo }}</span>
        </el-form-item>
        <el-form-item label="支付渠道" prop="channel">
          <el-select v-model="cbForm.channel" style="width: 100%">
            <el-option v-for="(label, code) in PAY_CHANNEL" :key="code" :label="label" :value="code" />
          </el-select>
        </el-form-item>
        <el-form-item label="渠道流水号" prop="channelFlowNo">
          <el-input v-model="cbForm.channelFlowNo" placeholder="渠道侧流水号，唯一" />
        </el-form-item>
        <el-form-item label="回调金额" prop="amount">
          <el-input v-model="cbForm.amount" />
        </el-form-item>
        <el-form-item label="支付结果">
          <el-radio-group v-model="cbForm.success">
            <el-radio :value="true">成功</el-radio>
            <el-radio :value="false">失败</el-radio>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="callbackVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCallback">发送回调</el-button>
      </template>
    </el-dialog>

    <!-- 取消 / 退款 -->
    <el-dialog v-model="cancelVisible" title="取消订单" width="440px">
      <el-form label-width="90px">
        <el-form-item label="订单号">
          <span class="decp-mono">{{ cancelForm.orderNo }}</span>
        </el-form-item>
        <el-form-item label="取消原因">
          <el-input v-model="cancelForm.reason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="cancelVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCancel">确认取消</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="refundVisible" title="订单退款" width="460px">
      <el-form ref="rfRef" :model="refundForm" :rules="refundRules" label-width="100px">
        <el-form-item label="订单号">
          <span class="decp-mono">{{ refundForm.orderNo }}</span>
        </el-form-item>
        <el-form-item label="退款金额" prop="refundAmount">
          <el-input v-model="refundForm.refundAmount" />
        </el-form-item>
        <el-form-item label="退款方式">
          <el-select v-model="refundForm.refundMethod" style="width: 100%">
            <el-option label="原路退回" value="ORIGINAL" />
          </el-select>
        </el-form-item>
        <el-form-item label="退款原因" prop="refundReason">
          <el-input v-model="refundForm.refundReason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="refundVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitRefund">确认退款</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { tradeApi } from '@/api'
import { useAuthStore } from '@/stores/auth'
import { useRecordsStore } from '@/stores/records'
import { ORDER_STATUS, PAY_CHANNEL, meta, money, newReqId } from '@/utils/format'

const auth = useAuthStore()
const records = useRecordsStore()
const submitting = ref(false)

const canOrder = computed(() => auth.hasRole('BUYER_STAFF'))

const orderRows = computed(() =>
  records.list('order').map((r) => ({
    ...r,
    orderNo: String(r.orderNo ?? r.id),
    listingNo: String(r.listingNo ?? ''),
    quantity: Number(r.quantity ?? 0),
    totalAmount: String(r.totalAmount ?? '0'),
    payChannel: String(r.payChannel ?? ''),
    status: String(r.status ?? ''),
    tsText: new Date(Number(r.ts)).toLocaleString('zh-CN', { hour12: false }),
  })),
)

const activeListings = computed(() =>
  records.list('listing').filter((r) => r.status === 'ACTIVE'),
)

/* ------------------------------------------------------------- 创建订单 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({
  listingNo: '',
  quantity: 1,
  payChannel: 'WECHAT',
  totalAmount: '',
  currency: 'CNY',
})

const addRules: FormRules = {
  listingNo: [{ required: true, message: '请输入挂牌单号', trigger: 'change' }],
  quantity: [{ required: true, message: '请输入数量', trigger: 'blur' }],
}

function openAdd(): void {
  Object.assign(addForm, {
    listingNo: '',
    quantity: 1,
    payChannel: 'WECHAT',
    totalAmount: '',
    currency: 'CNY',
  })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await tradeApi.addOrder(
      {
        listingNo: addForm.listingNo,
        quantity: addForm.quantity,
        payChannel: addForm.payChannel,
        totalAmount: addForm.totalAmount || null,
        currency: addForm.currency,
      },
      newReqId(),
    )
    records.put({
      id: res.orderNo,
      domain: 'order',
      title: res.orderNo,
      orderNo: res.orderNo,
      listingNo: res.listingNo,
      prodNo: res.prodNo,
      quantity: res.quantity,
      unitPrice: res.unitPrice,
      totalAmount: res.totalAmount,
      payChannel: res.payChannel ?? '',
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`下单成功：${res.orderNo}，金额 ${money(res.totalAmount)}`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------------- 支付 */

const payVisible = ref(false)
const payForm = reactive({ orderNo: '', amount: '', payChannel: 'WECHAT' })

function openPay(row: Record<string, unknown>): void {
  Object.assign(payForm, {
    orderNo: String(row.orderNo ?? ''),
    amount: String(row.totalAmount ?? ''),
    payChannel: String(row.payChannel ?? 'WECHAT'),
  })
  payVisible.value = true
}

async function submitPay(): Promise<void> {
  submitting.value = true
  try {
    const res = await tradeApi.commitPayment(
      { orderNo: payForm.orderNo, payChannel: payForm.payChannel },
      newReqId(),
    )
    records.patch('order', payForm.orderNo, {
      payChannel: res.payChannel,
      payFlowNo: res.payFlowNo,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`支付流水 ${res.payFlowNo} 已生成`)
    payVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ----------------------------------------------------------- 渠道回调 */

const callbackVisible = ref(false)
const cbRef = ref<FormInstance>()
const cbForm = reactive({
  orderNo: '',
  channel: 'WECHAT',
  channelFlowNo: '',
  amount: '',
  success: true,
})

const cbRules: FormRules = {
  channelFlowNo: [{ required: true, message: '请输入渠道流水号', trigger: 'blur' }],
  amount: [{ required: true, message: '请输入回调金额', trigger: 'blur' }],
}

function openCallback(row: Record<string, unknown>): void {
  Object.assign(cbForm, {
    orderNo: String(row.orderNo ?? ''),
    channel: String(row.payChannel ?? 'WECHAT'),
    channelFlowNo: `CF-${String(row.orderNo ?? '')}-${Date.now()}`,
    amount: String(row.totalAmount ?? ''),
    success: true,
  })
  callbackVisible.value = true
}

async function submitCallback(): Promise<void> {
  if (!cbRef.value) return
  const ok = await cbRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await tradeApi.syncPaymentCallback({
      channel: cbForm.channel,
      channelFlowNo: cbForm.channelFlowNo,
      orderNo: cbForm.orderNo,
      amount: cbForm.amount,
      success: cbForm.success,
    })
    records.patch('order', cbForm.orderNo, { status: res.status ?? 'PAID', ts: Date.now() })
    if (res.duplicate) {
      ElMessage.warning('该渠道流水号已处理过，属重复回调')
    } else {
      ElMessage.success(`回调已处理，订单状态 ${res.status}`)
    }
    callbackVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------------- 取消 */

const cancelVisible = ref(false)
const cancelForm = reactive({ orderNo: '', reason: '' })

function openCancel(row: Record<string, unknown>): void {
  Object.assign(cancelForm, { orderNo: String(row.orderNo ?? ''), reason: '' })
  cancelVisible.value = true
}

async function submitCancel(): Promise<void> {
  submitting.value = true
  try {
    const res = await tradeApi.updateOrder(
      { orderNo: cancelForm.orderNo, action: 'CANCEL', reason: cancelForm.reason || null },
      newReqId(),
    )
    records.patch('order', cancelForm.orderNo, { status: res.status, ts: Date.now() })
    ElMessage.success(`订单 ${res.orderNo} 已取消`)
    cancelVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------------- 退款 */

const refundVisible = ref(false)
const rfRef = ref<FormInstance>()
const refundForm = reactive({
  orderNo: '',
  refundAmount: '',
  refundMethod: 'ORIGINAL',
  refundReason: '',
})

const refundRules: FormRules = {
  refundAmount: [{ required: true, message: '请输入退款金额', trigger: 'blur' }],
  refundReason: [{ required: true, message: '请输入退款原因', trigger: 'blur' }],
}

function openRefund(row: Record<string, unknown>): void {
  Object.assign(refundForm, {
    orderNo: String(row.orderNo ?? ''),
    refundAmount: String(row.totalAmount ?? ''),
    refundMethod: 'ORIGINAL',
    refundReason: '',
  })
  refundVisible.value = true
}

async function submitRefund(): Promise<void> {
  if (!rfRef.value) return
  const ok = await rfRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await tradeApi.updateOrder(
      {
        orderNo: refundForm.orderNo,
        action: 'REFUND',
        refundAmount: refundForm.refundAmount,
        refundMethod: refundForm.refundMethod,
        refundReason: refundForm.refundReason,
      },
      newReqId(),
    )
    records.patch('order', refundForm.orderNo, {
      status: res.status,
      refundNo: res.refundNo,
      ts: Date.now(),
    })
    ElMessage.success(`退款成功，退款单 ${res.refundNo}`)
    refundVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
