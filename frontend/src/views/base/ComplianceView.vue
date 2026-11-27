<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">合规审查</h2>
        <p class="decp-page-desc">
          I-COMP-001 审查单创建 / I-COMP-002 审查结论提交（审查单号 CR 开头）
        </p>
      </div>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      审查单在产品登记时由产品服务自动提交并返回 reviewNo；此处可对 DRAFT/PENDING 产品再次送审，
      或对已有审查单提交结论。后端暂无审查单查询接口，下表为本工作台本机留痕。
    </el-alert>

    <el-row :gutter="16">
      <el-col :span="9">
        <div class="decp-card">
          <template v-if="canSubmit">
            <div class="decp-toolbar"><strong>提交审查单</strong></div>
            <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="90px">
              <el-form-item label="产品编号" prop="prodNo">
                <el-select
                  v-model="addForm.prodNo"
                  filterable
                  remote
                  :remote-method="searchProducts"
                  :loading="productLoading"
                  placeholder="输入产品编号关键字检索"
                  style="width: 100%"
                >
                  <el-option v-for="p in products" :key="p.prodNo" :label="`${p.prodNo} ${p.prodName}`" :value="p.prodNo" />
                </el-select>
              </el-form-item>
              <el-form-item label="申请人">
                <el-input v-model="addForm.applicantUser" :placeholder="`缺省为当前用户 ${auth.userNo}`" />
              </el-form-item>
              <el-form-item>
                <el-button type="primary" :loading="submitting" @click="submitAdd">送审</el-button>
              </el-form-item>
            </el-form>
          </template>

          <template v-if="canAudit">
            <div class="decp-toolbar"><strong>提交审查结论</strong></div>
            <el-form ref="auditRef" :model="auditForm" :rules="auditRules" label-width="90px">
              <el-form-item label="审查单号" prop="reviewNo">
                <el-select
                  v-model="auditForm.reviewNo"
                  filterable
                  allow-create
                  default-first-option
                  placeholder="选择本机记录或手动输入"
                  style="width: 100%"
                >
                  <el-option
                    v-for="r in pendingReviews"
                    :key="r.id"
                    :label="`${r.id}（${r.prodNo ?? ''}）`"
                    :value="r.id"
                  />
                </el-select>
              </el-form-item>
              <el-form-item label="结论" prop="reviewResult">
                <el-radio-group v-model="auditForm.reviewResult">
                  <el-radio value="APPROVED">通过</el-radio>
                  <el-radio value="REJECTED">驳回</el-radio>
                </el-radio-group>
              </el-form-item>
              <el-form-item v-if="auditForm.reviewResult === 'REJECTED'" label="驳回原因">
                <el-input v-model="auditForm.rejectReason" type="textarea" :rows="2" maxlength="1000" />
              </el-form-item>
              <el-form-item>
                <el-button type="primary" :loading="submitting" @click="submitAudit">提交结论</el-button>
              </el-form-item>
            </el-form>
          </template>
        </div>
      </el-col>

      <el-col :span="15">
        <div class="decp-card">
          <div class="decp-toolbar">
            <strong>审查单留痕</strong>
            <div class="grow" />
            <el-button link type="primary" @click="records.clear('compliance')">清空</el-button>
          </div>
          <el-table :data="reviewRows" border stripe>
            <el-table-column prop="id" label="审查单号" width="150" />
            <el-table-column prop="prodNo" label="产品编号" width="150" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="meta(REVIEW_STATUS, row.status).type">
                  {{ meta(REVIEW_STATUS, row.status).label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="applicantUser" label="申请人" width="130" />
            <el-table-column prop="rejectReason" label="驳回原因" min-width="180">
              <template #default="{ row }">{{ row.rejectReason || '-' }}</template>
            </el-table-column>
            <el-table-column prop="tsText" label="最近操作时间" width="170" />
          </el-table>
          <el-empty v-if="!reviewRows.length" description="本机暂无审查单记录" :image-size="80" />
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { complianceApi, productApi } from '@/api'
import type { ProductItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { useRecordsStore } from '@/stores/records'
import { REVIEW_STATUS, meta, newReqId } from '@/utils/format'

const auth = useAuthStore()
const records = useRecordsStore()

const canSubmit = computed(() => auth.hasRole('SUPPLIER_STAFF'))
const canAudit = computed(() => auth.hasRole('COMP_OFFICER'))

const reviewRows = computed(() =>
  records.list('compliance').map((r) => ({
    ...r,
    tsText: new Date(Number(r.ts)).toLocaleString('zh-CN', { hour12: false }),
  })),
)

const pendingReviews = computed(() =>
  records.list('compliance').filter((r) => r.status === 'PENDING'),
)

/* ------------------------------------------------------------- 送审 */

const products = ref<ProductItem[]>([])
const productLoading = ref(false)
const addRef = ref<FormInstance>()
const submitting = ref(false)
const addForm = reactive({ prodNo: '', applicantUser: '' })

const addRules: FormRules = {
  prodNo: [{ required: true, message: '请选择产品', trigger: 'change' }],
}

async function searchProducts(keyword: string): Promise<void> {
  productLoading.value = true
  try {
    const res = await productApi.query({
      keyword: keyword || null,
      pageNum: 1,
      pageSize: 50,
    })
    products.value = res.prodList ?? []
  } finally {
    productLoading.value = false
  }
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await complianceApi.add(
      { prodNo: addForm.prodNo, applicantUser: addForm.applicantUser || null },
      newReqId(),
    )
    records.put({
      id: res.reviewNo,
      domain: 'compliance',
      title: res.reviewNo,
      prodNo: addForm.prodNo,
      applicantUser: addForm.applicantUser || auth.userNo,
      status: res.status,
      ts: Date.now(),
    })
    ElMessage.success(`送审成功，审查单号 ${res.reviewNo}`)
    addForm.prodNo = ''
    addForm.applicantUser = ''
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------- 审查结论 */

const auditRef = ref<FormInstance>()
const auditForm = reactive({
  reviewNo: '',
  reviewResult: 'APPROVED',
  rejectReason: '',
})

const auditRules: FormRules = {
  reviewNo: [{ required: true, message: '请输入审查单号', trigger: 'change' }],
  reviewResult: [{ required: true, message: '请选择结论', trigger: 'change' }],
}

async function submitAudit(): Promise<void> {
  if (!auditRef.value) return
  const ok = await auditRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await complianceApi.audit(
      {
        reviewNo: auditForm.reviewNo,
        reviewResult: auditForm.reviewResult,
        rejectReason: auditForm.reviewResult === 'REJECTED' ? auditForm.rejectReason || null : null,
      },
      newReqId(),
    )
    records.patch('compliance', auditForm.reviewNo, {
      status: res.status,
      rejectReason: auditForm.rejectReason,
      ts: Date.now(),
    })
    ElMessage.success(`结论已提交，审查单 ${res.reviewNo} 状态 ${res.status}`)
    auditForm.rejectReason = ''
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

onMounted(() => {
  void searchProducts('')
})
</script>
