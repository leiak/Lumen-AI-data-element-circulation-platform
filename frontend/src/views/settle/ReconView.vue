<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">日终对账</h2>
        <p class="decp-page-desc">I-RECON-001 对账执行 / I-RECON-002 对账结果查询</p>
      </div>
      <el-button v-if="canRun" type="success" @click="openCall">执行对账</el-button>
    </div>

    <el-alert type="warning" :closable="false" show-icon class="decp-hint">
      差异超阈时后端返回 030012 告警码——业务仍是成功，页面已按黄色提示处理，
      对账结果照常入库，不会当成错误弹窗。
    </el-alert>

    <div class="decp-card">
      <div class="decp-toolbar">
        <el-date-picker
          v-model="range"
          type="daterange"
          value-format="YYYY-MM-DD"
          range-separator="至"
          start-placeholder="开始日期"
          end-placeholder="结束日期"
          style="width: 260px"
        />
        <el-select v-model="query.channel" placeholder="支付渠道" clearable style="width: 130px">
          <el-option v-for="(label, code) in PAY_CHANNEL" :key="code" :label="label" :value="code" />
        </el-select>
        <el-select v-model="query.status" placeholder="对账状态" clearable style="width: 130px">
          <el-option label="平账" value="BALANCED" />
          <el-option label="有差异" value="UNBALANCED" />
        </el-select>
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table v-loading="loading" :data="rows" border stripe>
        <el-table-column prop="reconNo" label="对账单号" width="140" />
        <el-table-column prop="reconDate" label="对账日期" width="110" />
        <el-table-column prop="channel" label="渠道" width="100">
          <template #default="{ row }">{{ PAY_CHANNEL[row.channel] ?? row.channel }}</template>
        </el-table-column>
        <el-table-column prop="systemCount" label="系统笔数" width="90" />
        <el-table-column prop="channelCount" label="渠道笔数" width="90" />
        <el-table-column label="差异金额" width="130">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.diffAmount) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="diffCount" label="差异笔数" width="90" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(RECON_STATUS, row.status).type">
              {{ meta(RECON_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="handleUser" label="处理人" width="130" />
        <el-table-column prop="crtTime" label="创建时间" width="170" />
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

    <!-- 执行对账 -->
    <el-dialog v-model="callVisible" title="执行日终对账" width="480px">
      <el-form ref="callRef" :model="callForm" :rules="callRules" label-width="100px">
        <el-form-item label="对账日期" prop="reconDate">
          <el-date-picker v-model="callForm.reconDate" type="date" value-format="YYYY-MM-DD" />
        </el-form-item>
        <el-form-item label="支付渠道" prop="channel">
          <el-select v-model="callForm.channel" style="width: 100%">
            <el-option v-for="(label, code) in PAY_CHANNEL" :key="code" :label="label" :value="code" />
          </el-select>
        </el-form-item>
        <el-form-item label="账单文件路径">
          <el-input v-model="callForm.billFilePath" maxlength="500" placeholder="留空则使用系统模拟账单" />
        </el-form-item>
        <el-form-item label="处理备注">
          <el-input v-model="callForm.handleNote" type="textarea" :rows="2" maxlength="1000" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="callVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitCall">执行</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { reconApi } from '@/api'
import type { ReconItem } from '@/api/types'
import { useAuthStore } from '@/stores/auth'
import { PAY_CHANNEL, RECON_STATUS, meta, money, newReqId, today } from '@/utils/format'

const auth = useAuthStore()
const canRun = computed(() => auth.hasRole('FIN_MGR'))

const rows = ref<ReconItem[]>([])
const loading = ref(false)
const totalCount = ref(0)
const pageNo = ref(1)
const pageSize = ref(20)
const range = ref<string[]>([])

const query = reactive<{ channel: string; status: string }>({ channel: '', status: '' })

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await reconApi.query({
      pageNo: pageNo.value,
      pageSize: pageSize.value,
      startDate: range.value?.[0] ?? null,
      endDate: range.value?.[1] ?? null,
      channel: query.channel || null,
      status: query.status || null,
    })
    rows.value = res.list ?? []
    totalCount.value = res.totalCount ?? 0
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    loading.value = false
  }
}

function reload(): void {
  pageNo.value = 1
  void load()
}

/* ------------------------------------------------------------- 执行 */

const callVisible = ref(false)
const callRef = ref<FormInstance>()
const submitting = ref(false)
const callForm = reactive({
  reconDate: '',
  channel: 'WECHAT',
  billFilePath: '',
  handleNote: '',
})

const callRules: FormRules = {
  reconDate: [{ required: true, message: '请选择对账日期', trigger: 'change' }],
  channel: [{ required: true, message: '请选择支付渠道', trigger: 'change' }],
}

function openCall(): void {
  Object.assign(callForm, {
    reconDate: today(),
    channel: 'WECHAT',
    billFilePath: '',
    handleNote: '',
  })
  callVisible.value = true
}

async function submitCall(): Promise<void> {
  if (!callRef.value) return
  const ok = await callRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await reconApi.call(
      {
        reconDate: callForm.reconDate,
        channel: callForm.channel,
        billFilePath: callForm.billFilePath || null,
      },
      newReqId(),
    )
    // 差异超阈时后端返回 030012，http 层已按告警提示处理，数据仍正常返回
    ElMessage.success(
      `对账完成：${res.reconNo}，系统 ${res.systemCount} 笔 / 渠道 ${res.channelCount} 笔，差异 ${money(res.diffAmount)}`,
    )
    callVisible.value = false
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>
