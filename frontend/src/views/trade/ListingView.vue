<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">挂牌管理</h2>
        <p class="decp-page-desc">
          I-LIST-001 挂牌申请 / I-LIST-002 挂牌审核 / I-LIST-003 调价 / I-LIST-004 撤回
        </p>
      </div>
      <el-button v-if="canApply" type="success" @click="openApply">发起挂牌</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      挂牌须产品已通过合规审查（状态 ACTIVE）；价格须大于 0、挂牌期限不超过 365 天。
      后端暂无挂牌查询接口，下表为本工作台本机留痕。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>挂牌单</strong>
        <div class="grow" />
        <el-button link type="primary" @click="records.clear('listing')">清空</el-button>
      </div>

      <el-table :data="listingRows" border stripe>
        <el-table-column prop="listingNo" label="挂牌单号" width="150" />
        <el-table-column prop="prodNo" label="产品编号" width="140" />
        <el-table-column label="挂牌价" width="130">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.price) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="validDays" label="有效天数" width="90" />
        <el-table-column prop="expireDate" label="到期日期" width="110" />
        <el-table-column label="状态" width="110">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(LISTING_STATUS, row.status).type">
              {{ meta(LISTING_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="tsText" label="最近操作" width="170" />
        <el-table-column label="操作" width="190" fixed="right">
          <template #default="{ row }">
            <el-button v-if="canAudit" link type="primary" @click="openAudit(row)">审核</el-button>
            <el-button v-if="canApply" link type="warning" @click="openUpdate(row)">调价</el-button>
            <el-button v-if="canApply" link type="danger" @click="openFreeze(row)">撤回</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!listingRows.length" description="本机暂无挂牌单" :image-size="80" />
    </div>

    <!-- 挂牌申请 -->
    <el-dialog v-model="applyVisible" title="发起挂牌" width="460px">
      <el-form ref="applyRef" :model="applyForm" :rules="applyRules" label-width="100px">
        <el-form-item label="产品" prop="prodNo">
          <el-select
            v-model="applyForm.prodNo"
            filterable
            remote
            :remote-method="searchProducts"
            :loading="productLoading"
            placeholder="仅可选已生效（ACTIVE）产品"
            style="width: 100%"
          >
            <el-option v-for="p in products" :key="p.prodNo" :label="`${p.prodNo} ${p.prodName}`" :value="p.prodNo" />
          </el-select>
        </el-form-item>
        <el-form-item label="挂牌价" prop="price">
          <el-input v-model="applyForm.price" placeholder="大于 0 的金额" />
        </el-form-item>
        <el-form-item label="币种">
          <el-select v-model="applyForm.currency" style="width: 100%">
            <el-option label="人民币" value="CNY" />
          </el-select>
        </el-form-item>
        <el-form-item label="有效天数" prop="validDays">
          <el-input-number v-model="applyForm.validDays" :min="1" :max="365" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applyVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitApply">提交</el-button>
      </template>
    </el-dialog>

    <!-- 挂牌审核 -->
    <el-dialog v-model="auditVisible" title="挂牌审核" width="440px">
      <el-form label-width="90px">
        <el-form-item label="挂牌单号">
          <span class="decp-mono">{{ auditForm.listingNo }}</span>
        </el-form-item>
        <el-form-item label="审核结论" required>
          <el-radio-group v-model="auditForm.auditResult">
            <el-radio value="APPROVED">通过</el-radio>
            <el-radio value="REJECTED">驳回</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item v-if="auditForm.auditResult === 'REJECTED'" label="驳回原因">
          <el-input v-model="auditForm.rejectReason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="auditVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAudit">提交</el-button>
      </template>
    </el-dialog>

    <!-- 调价 -->
    <el-dialog v-model="updateVisible" title="挂牌调价" width="440px">
      <el-form label-width="100px">
        <el-form-item label="挂牌单号">
          <span class="decp-mono">{{ updateForm.listingNo }}</span>
        </el-form-item>
        <el-form-item label="新价格" required>
          <el-input v-model="updateForm.newPrice" placeholder="大于 0 的金额" />
        </el-form-item>
        <el-form-item label="调价原因" required>
          <el-input v-model="updateForm.reason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="updateVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitUpdate">提交</el-button>
      </template>
    </el-dialog>

    <!-- 撤回 -->
    <el-dialog v-model="freezeVisible" title="挂牌撤回" width="420px">
      <el-form label-width="90px">
        <el-form-item label="挂牌单号">
          <span class="decp-mono">{{ freezeForm.listingNo }}</span>
        </el-form-item>
        <el-form-item label="撤回原因">
          <el-input v-model="freezeForm.reason" type="textarea" :rows="2" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="freezeVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitFreeze">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage, type FormRules } from 'element-plus'
import { productApi, tradeApi } from '@/api'
import type { ProductItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useRecordsStore } from '@/stores/records'
import { LISTING_STATUS, meta, money, newReqId } from '@/utils/format'

const auth = useAuthStore()
const records = useRecordsStore()
const submitting = ref(false)

const canApply = computed(() => auth.hasRole('SUPPLIER_STAFF'))
const canAudit = computed(() => auth.hasRole('OPS_MGR'))

const listingRows = computed(() =>
  records.list('listing').map((r) => ({
    ...r,
    listingNo: String(r.listingNo ?? r.id),
    prodNo: String(r.prodNo ?? ''),
    price: String(r.price ?? '0'),
    validDays: Number(r.validDays ?? 0),
    expireDate: String(r.expireDate ?? ''),
    status: String(r.status ?? ''),
    tsText: new Date(Number(r.ts)).toLocaleString('zh-CN', { hour12: false }),
  })),
)

/* ------------------------------------------------------------- 挂牌申请 */

const applyVisible = ref(false)
const products = ref<ProductItem[]>([])
const productLoading = ref(false)
const applyForm = reactive({ prodNo: '', price: '', currency: 'CNY', validDays: 30 })

const applyRules: FormRules = {
  prodNo: [{ required: true, message: '请选择产品', trigger: 'change' }],
  price: [
    {
      validator: (_r, value: string, cb) => {
        const num = Number(value)
        cb(Number.isFinite(num) && num > 0 ? undefined : new Error('价格须大于 0'))
      },
      trigger: 'blur',
    },
  ],
}

async function searchProducts(keyword: string): Promise<void> {
  productLoading.value = true
  try {
    const res = await productApi.query({
      keyword: keyword || null,
      status: 'ACTIVE',
      pageNum: 1,
      pageSize: 50,
    })
    products.value = res.prodList ?? []
  } finally {
    productLoading.value = false
  }
}

function openApply(): void {
  Object.assign(applyForm, { prodNo: '', price: '', currency: 'CNY', validDays: 30 })
  applyVisible.value = true
  void searchProducts('')
}

async function submitApply(): Promise<void> {
  if (!applyForm.prodNo) {
    ElMessage.warning('请选择产品')
    return
  }
  if (!(Number(applyForm.price) > 0)) {
    ElMessage.warning('价格须大于 0')
    return
  }
  submitting.value = true
  try {
    const res = await tradeApi.applyListing(
      {
        prodNo: applyForm.prodNo,
        price: applyForm.price,
        currency: applyForm.currency,
        validDays: applyForm.validDays,
      },
      newReqId(),
    )
    records.put({
      id: res.listingNo,
      domain: 'listing',
      title: res.listingNo,
      listingNo: res.listingNo,
      prodNo: res.prodNo,
      price: res.price,
      validDays: res.validDays,
      expireDate: res.expireDate,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`挂牌申请成功：${res.listingNo}`)
    applyVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 挂牌审核 */

const auditVisible = ref(false)
const auditForm = reactive({ listingNo: '', auditResult: 'APPROVED', rejectReason: '' })

function openAudit(row: Record<string, unknown>): void {
  Object.assign(auditForm, {
    listingNo: String(row.listingNo ?? ''),
    auditResult: 'APPROVED',
    rejectReason: '',
  })
  auditVisible.value = true
}

async function submitAudit(): Promise<void> {
  submitting.value = true
  try {
    const res = await tradeApi.auditListing(
      {
        listingNo: auditForm.listingNo,
        auditResult: auditForm.auditResult,
        rejectReason: auditForm.auditResult === 'REJECTED' ? auditForm.rejectReason || null : null,
      },
      newReqId(),
    )
    records.patch('listing', auditForm.listingNo, {
      status: res.status,
      rejectReason: res.rejectReason,
      expireDate: res.expireDate ?? '',
      ts: Date.now(),
    })
    ElMessage.success(`审核完成，挂牌单 ${res.listingNo} 状态 ${res.status}`)
    auditVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------------- 调价 */

const updateVisible = ref(false)
const updateForm = reactive({ listingNo: '', newPrice: '', reason: '' })

function openUpdate(row: Record<string, unknown>): void {
  Object.assign(updateForm, { listingNo: String(row.listingNo ?? ''), newPrice: '', reason: '' })
  updateVisible.value = true
}

async function submitUpdate(): Promise<void> {
  if (!updateForm.reason.trim()) {
    ElMessage.warning('调价原因必填')
    return
  }
  if (!(Number(updateForm.newPrice) > 0)) {
    ElMessage.warning('新价格须大于 0')
    return
  }
  submitting.value = true
  try {
    const res = await tradeApi.updateListing(
      {
        listingNo: updateForm.listingNo,
        operateType: 'REPRICE',
        newPrice: updateForm.newPrice,
        reason: updateForm.reason,
      },
      newReqId(),
    )
    records.patch('listing', updateForm.listingNo, {
      price: res.newPrice,
      oldPrice: res.oldPrice,
      ts: Date.now(),
    })
    ElMessage.success(`调价成功：${res.oldPrice} → ${res.newPrice}，通知 ${res.notifyCount} 个需方`)
    updateVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------------- 撤回 */

const freezeVisible = ref(false)
const freezeForm = reactive({ listingNo: '', reason: '' })

function openFreeze(row: Record<string, unknown>): void {
  Object.assign(freezeForm, { listingNo: String(row.listingNo ?? ''), reason: '' })
  freezeVisible.value = true
}

async function submitFreeze(): Promise<void> {
  submitting.value = true
  try {
    const res = await tradeApi.freezeListing(
      { listingNo: freezeForm.listingNo, reason: freezeForm.reason || null },
      newReqId(),
    )
    records.patch('listing', freezeForm.listingNo, { status: res.status, ts: Date.now() })
    ElMessage.success(`挂牌单 ${res.listingNo} 已撤回`)
    freezeVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
