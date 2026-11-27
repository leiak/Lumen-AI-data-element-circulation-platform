<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">交易统计</h2>
        <p class="decp-page-desc">I-RECON-003 交易统计查询 / I-RECON-004 统计报表导出</p>
      </div>
      <el-button type="primary" :loading="exporting" @click="doExport">导出报表</el-button>
    </div>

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
        <el-select v-model="groupBy" style="width: 140px">
          <el-option v-for="(label, code) in GROUP_BY" :key="code" :label="label" :value="code" />
        </el-select>
        <el-button type="primary" @click="load">查询</el-button>
      </div>
    </div>

    <el-row :gutter="16">
      <el-col :span="6">
        <div class="decp-card">
          <div class="decp-card-title">交易总额</div>
          <div class="decp-stat decp-money">{{ money(stat.totalAmount) }}</div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="decp-card">
          <div class="decp-card-title">订单数</div>
          <div class="decp-stat decp-mono">{{ stat.orderCount ?? 0 }}</div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="decp-card">
          <div class="decp-card-title">结算金额</div>
          <div class="decp-stat decp-money">{{ money(stat.settleAmount) }}</div>
        </div>
      </el-col>
      <el-col :span="6">
        <div class="decp-card">
          <div class="decp-card-title">退款金额</div>
          <div class="decp-stat decp-money">{{ money(stat.refundAmount) }}</div>
        </div>
      </el-col>
    </el-row>

    <div class="decp-card">
      <div class="decp-toolbar">
        <strong>统计明细</strong>
        <div class="grow" />
        <span class="decp-hint-inline">
          {{ stat.startDate }} ~ {{ stat.endDate }} · {{ GROUP_BY[stat.groupBy] ?? stat.groupBy }}
        </span>
      </div>

      <el-table v-loading="loading" :data="stat.statRows ?? []" border stripe>
        <el-table-column prop="groupKey" label="分组" width="180" />
        <el-table-column prop="orderCount" label="订单数" width="110" />
        <el-table-column label="交易金额" width="150">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.tradeAmount) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结算金额" width="150">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.settleAmount) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="退款金额" width="150">
          <template #default="{ row }">
            <span class="decp-money">{{ money(row.refundAmount) }}</span>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!(stat.statRows ?? []).length" description="所选区间暂无交易数据" :image-size="80" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { reconApi } from '@/api'
import type { TradeStatResult } from '@/api/types'
import { GROUP_BY, money, newReqId, recentRange } from '@/utils/format'

const range = ref<string[]>([])
const groupBy = ref('DAY')
const loading = ref(false)
const exporting = ref(false)

const stat = reactive<TradeStatResult>({
  startDate: '',
  endDate: '',
  groupBy: 'DAY',
  statRows: [],
  totalAmount: '0',
  orderCount: 0,
  settleAmount: '0',
  refundAmount: '0',
})

async function load(): Promise<void> {
  if (!range.value || range.value.length !== 2) return
  loading.value = true
  try {
    const res = await reconApi.tradeStat({
      startDate: range.value[0],
      endDate: range.value[1],
      groupBy: groupBy.value,
    })
    Object.assign(stat, res)
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    loading.value = false
  }
}

async function doExport(): Promise<void> {
  if (!range.value || range.value.length !== 2) {
    ElMessage.warning('请选择统计区间')
    return
  }
  exporting.value = true
  try {
    const res = await reconApi.exportTradeStat(
      {
        startDate: range.value[0],
        endDate: range.value[1],
        groupBy: groupBy.value,
      },
      newReqId(),
    )
    ElMessage.success(`导出任务已生成：${res.fileName}`)
    ElMessage.warning('后端导出接口只返回对象存储键（exportFileId），未提供下载 URL')
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  const { startDate, endDate } = recentRange(30)
  range.value = [startDate, endDate]
  void load()
})
</script>
