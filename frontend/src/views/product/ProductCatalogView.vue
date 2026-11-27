<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">产品目录</h2>
        <p class="decp-page-desc">
          I-PROD-003 产品目录检索（需方仅可见 ACTIVE 脱敏视图，组织隔离由后端注入）
        </p>
      </div>
    </div>

    <div class="decp-card">
      <div class="decp-toolbar">
        <el-input
          v-model="query.keyword"
          placeholder="产品名称关键字"
          clearable
          style="width: 200px"
          @keyup.enter="reload"
        />
        <el-input
          v-model="query.prodNo"
          placeholder="产品编号"
          clearable
          style="width: 160px"
          @keyup.enter="reload"
        />
        <el-select v-model="query.grade" placeholder="分级" clearable style="width: 120px">
          <el-option v-for="(m, code) in GRADE" :key="code" :label="m.label" :value="code" />
        </el-select>
        <el-select v-model="query.prodForm" placeholder="形态" clearable style="width: 130px">
          <el-option v-for="(m, code) in PROD_FORM" :key="code" :label="m.label" :value="code" />
        </el-select>
        <el-select v-model="query.status" placeholder="状态" clearable style="width: 120px">
          <el-option v-for="(m, code) in PRODUCT_STATUS" :key="code" :label="m.label" :value="code" />
        </el-select>
        <el-button type="primary" @click="reload">查询</el-button>
        <div class="grow" />
        <span class="decp-hint-inline">共 {{ total }} 条</span>
      </div>

      <el-table v-loading="loading" :data="rows" border stripe>
        <el-table-column prop="prodNo" label="产品编号" width="150" />
        <el-table-column prop="prodName" label="产品名称" min-width="200" show-overflow-tooltip />
        <el-table-column label="形态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(PROD_FORM, row.prodForm).type">
              {{ meta(PROD_FORM, row.prodForm).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="categoryCode" label="分类" width="110" />
        <el-table-column label="分级" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.grade === 'L4' || row.grade === 'L3' ? 'warning' : 'info'">
              {{ meta(GRADE, row.grade).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="supplierOrg" label="供方组织" width="110" />
        <el-table-column prop="versionNo" label="版本" width="70" />
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="meta(PRODUCT_STATUS, row.status).type">
              {{ meta(PRODUCT_STATUS, row.status).label }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="crtTime" label="登记时间" width="170" />
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="showDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>

      <div class="decp-pager">
        <el-pagination
          v-model:current-page="pageNum"
          v-model:page-size="pageSize"
          :total="total"
          :page-sizes="[20, 50, 100]"
          layout="total, sizes, prev, pager, next"
          @current-change="load"
          @size-change="reload"
        />
      </div>
    </div>

    <el-drawer v-model="detailVisible" title="产品详情" size="460px">
      <el-descriptions v-if="current" :column="1" border>
        <el-descriptions-item label="产品编号">{{ current.prodNo }}</el-descriptions-item>
        <el-descriptions-item label="产品名称">{{ current.prodName }}</el-descriptions-item>
        <el-descriptions-item label="产品形态">{{ meta(PROD_FORM, current.prodForm).label }}</el-descriptions-item>
        <el-descriptions-item label="分类编码">{{ current.categoryCode }}</el-descriptions-item>
        <el-descriptions-item label="分级">{{ meta(GRADE, current.grade).label }}</el-descriptions-item>
        <el-descriptions-item label="供方组织">{{ current.supplierOrg }}</el-descriptions-item>
        <el-descriptions-item label="版本号">{{ current.versionNo }}</el-descriptions-item>
        <el-descriptions-item label="状态">{{ meta(PRODUCT_STATUS, current.status).label }}</el-descriptions-item>
        <el-descriptions-item label="脱敏标识">{{ current.maskFlag === '1' ? '已脱敏' : '未脱敏' }}</el-descriptions-item>
        <el-descriptions-item label="样本路径">{{ current.samplePath ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="登记时间">{{ current.crtTime ?? '-' }}</el-descriptions-item>
        <el-descriptions-item label="最近变更">{{ current.updTime ?? '-' }}</el-descriptions-item>
      </el-descriptions>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { productApi } from '@/api'
import type { ProductItem } from '@/api/types'
import { GRADE, PROD_FORM, PRODUCT_STATUS, meta } from '@/utils/format'

const rows = ref<ProductItem[]>([])
const loading = ref(false)
const total = ref(0)
const pageNum = ref(1)
const pageSize = ref(20)

const query = reactive<{
  keyword: string
  prodNo: string
  grade: string
  prodForm: string
  status: string
}>({ keyword: '', prodNo: '', grade: '', prodForm: '', status: '' })

const detailVisible = ref(false)
const current = ref<ProductItem | null>(null)

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await productApi.query({
      keyword: query.keyword || null,
      prodNo: query.prodNo || null,
      grade: query.grade || null,
      prodForm: query.prodForm || null,
      status: query.status || null,
      pageNum: pageNum.value,
      pageSize: pageSize.value,
    })
    rows.value = res.prodList ?? []
    total.value = res.total ?? 0
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    loading.value = false
  }
}

function reload(): void {
  pageNum.value = 1
  void load()
}

function showDetail(row: ProductItem): void {
  current.value = row
  detailVisible.value = true
}

onMounted(load)
</script>
