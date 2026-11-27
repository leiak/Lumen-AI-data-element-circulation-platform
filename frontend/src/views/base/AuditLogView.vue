<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">审计日志</h2>
        <p class="decp-page-desc">
          I-AUDIT-001 审计日志查询 / I-AUDIT-002 审计日志导出（AUDIT_VIEWER 专属）
        </p>
      </div>
      <el-button type="primary" :loading="exporting" @click="doExport">导出</el-button>
    </div>

    <div class="decp-card">
      <div class="decp-toolbar">
        <el-date-picker
          v-model="range"
          type="datetimerange"
          value-format="YYYY-MM-DD HH:mm:ss"
          range-separator="至"
          start-placeholder="开始时间"
          end-placeholder="结束时间"
          :default-time="['00:00:00', '23:59:59']"
          style="width: 380px"
        />
        <el-select v-model="query.bizDomain" placeholder="业务域" clearable style="width: 130px">
          <el-option v-for="(label, code) in BIZ_DOMAIN" :key="code" :label="label" :value="code" />
        </el-select>
        <el-input
          v-model="query.bizNo"
          placeholder="业务单号"
          clearable
          style="width: 170px"
          @keyup.enter="reload"
        />
        <el-select v-model="actionFilter" placeholder="动作类型" clearable style="width: 130px">
          <el-option v-for="(m, code) in AUDIT_ACTION" :key="code" :label="m.label" :value="code" />
        </el-select>
        <el-button type="primary" @click="reload">查询</el-button>
      </div>

      <el-table v-loading="loading" :data="rows" border stripe>
        <el-table-column prop="logNo" label="日志编号" width="150" />
        <el-table-column label="业务域" width="120">
          <template #default="{ row }">{{ BIZ_DOMAIN[row.bizDomain] ?? row.bizDomain }}</template>
        </el-table-column>
        <el-table-column prop="bizNo" label="业务单号" width="150" />
        <el-table-column label="动作" width="90">
          <template #default="{ row }">
            <el-tag size="small">{{ meta(AUDIT_ACTION, row.actionType).label }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="operUser" label="操作人" width="130" />
        <el-table-column prop="operOrg" label="操作组织" width="110" />
        <el-table-column prop="operTime" label="操作时间" width="170" />
        <el-table-column prop="operIp" label="IP" width="130" />
        <el-table-column label="操作" width="80" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openDetail(row)">快照</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="decp-pager">
        <el-pagination
          v-model:current-page="pageNo"
          v-model:page-size="pageSize"
          :total="totalCount"
          :page-sizes="[20, 50, 100, 200]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <!-- 审计快照 -->
    <el-drawer v-model="detailVisible" title="审计快照" size="520px">
      <el-descriptions v-if="current" :column="1" border>
        <el-descriptions-item label="日志编号">{{ current.logNo }}</el-descriptions-item>
        <el-descriptions-item label="业务域">{{ BIZ_DOMAIN[current.bizDomain] ?? current.bizDomain }}</el-descriptions-item>
        <el-descriptions-item label="业务单号">{{ current.bizNo }}</el-descriptions-item>
        <el-descriptions-item label="动作类型">{{ meta(AUDIT_ACTION, current.actionType).label }}</el-descriptions-item>
        <el-descriptions-item label="操作人">{{ current.operUser }}（{{ current.operOrg }}）</el-descriptions-item>
        <el-descriptions-item label="操作时间">{{ current.operTime }}</el-descriptions-item>
        <el-descriptions-item label="链路追踪">{{ current.traceId ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="结果标识">{{ current.resultFlag }}</el-descriptions-item>
      </el-descriptions>

      <h4 class="decp-drawer-title">变更前</h4>
      <pre class="decp-snapshot">{{ formatJson(current?.beforeValue) }}</pre>

      <h4 class="decp-drawer-title">变更后</h4>
      <pre class="decp-snapshot">{{ formatJson(current?.afterValue) }}</pre>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { auditApi } from '@/api'
import type { AuditLogItem } from '@/api/types'
import { AUDIT_ACTION, BIZ_DOMAIN, meta, newReqId, recentRange } from '@/utils/format'

const range = ref<string[]>([])
const actionFilter = ref('')
const rows = ref<AuditLogItem[]>([])
const loading = ref(false)
const exporting = ref(false)
const totalCount = ref(0)
const pageNo = ref(1)
const pageSize = ref(20)

const query = reactive<{ bizDomain: string; bizNo: string }>({ bizDomain: '', bizNo: '' })

const detailVisible = ref(false)
const current = ref<AuditLogItem | null>(null)

/** 审计查询要求 yyyy-MM-dd HH:mm:ss 且跨度不超过 1 年。 */
function defaultRange(): string[] {
  const { startDate, endDate } = recentRange(7)
  return [`${startDate} 00:00:00`, `${endDate} 23:59:59`]
}

async function load(): Promise<void> {
  if (!range.value || range.value.length !== 2) return
  loading.value = true
  try {
    const res = await auditApi.query({
      startTime: range.value[0],
      endTime: range.value[1],
      pageNo: pageNo.value,
      pageSize: pageSize.value,
      bizDomain: query.bizDomain || null,
      bizNo: query.bizNo || null,
    })
    const list = res.list ?? res.logList ?? []
    // 后端不接收动作类型过滤，按动作类型在结果集内二次筛选
    rows.value = actionFilter.value ? list.filter((r) => r.actionType === actionFilter.value) : list
    totalCount.value = res.totalCount ?? res.total ?? 0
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

function openDetail(row: AuditLogItem): void {
  current.value = row
  detailVisible.value = true
}

function formatJson(value: Record<string, unknown> | null | undefined): string {
  if (!value || !Object.keys(value).length) return '(空)'
  return Object.entries(value)
    .map(([k, v]) => `${k}: ${v === null || v === undefined ? '-' : String(v)}`)
    .join('\n')
}

async function doExport(): Promise<void> {
  if (!range.value || range.value.length !== 2) {
    ElMessage.warning('请选择时间区间')
    return
  }
  exporting.value = true
  try {
    const res = await auditApi.export(
      {
        startTime: range.value[0],
        endTime: range.value[1],
        bizDomain: query.bizDomain || null,
        bizNo: query.bizNo || null,
      },
      newReqId(),
    )
    ElMessage.success(`导出任务已生成：${res.fileName}（导出文件 ID ${res.exportFileId}）`)
    ElMessage.warning('后端导出接口只返回对象存储键，未提供下载 URL，需通过对象存储直取')
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    exporting.value = false
  }
}

onMounted(() => {
  range.value = defaultRange()
  void load()
})
</script>
