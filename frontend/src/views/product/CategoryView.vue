<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">分类管理</h2>
        <p class="decp-page-desc">
          I-PROD-006 分类新增 / I-PROD-007 分类修改（最多 5 层，仅叶子分类可挂产品）
        </p>
      </div>
      <el-button type="success" @click="openAdd">新增分类</el-button>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      后端暂无分类查询接口。下表由产品目录中已挂载的分类编码归集，
      并叠加本工作台新增的分类；叶子标识由后端在新增时返回。
    </el-alert>

    <div class="decp-card">
      <el-table v-loading="loading" :data="rows" border stripe>
        <el-table-column prop="categoryCode" label="分类编码" width="150" />
        <el-table-column prop="categoryName" label="分类名称" min-width="200" />
        <el-table-column prop="parentCode" label="上级分类" width="130" />
        <el-table-column prop="sortNo" label="排序" width="70" />
        <el-table-column prop="leafFlag" label="叶子节点" width="100">
          <template #default="{ row }">
            <el-tag size="small" :type="row.leafFlag === '1' ? 'success' : 'info'">
              {{ row.leafFlag === '1' ? '是' : '否' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="status" label="状态" width="90">
          <template #default="{ row }">{{ row.status || 'ACTIVE' }}</template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" @click="openUpdate(row)">修改</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>

    <!-- 新增分类 -->
    <el-dialog v-model="addVisible" title="新增分类" width="440px">
      <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
        <el-form-item label="分类编码" prop="categoryCode">
          <el-input v-model="addForm.categoryCode" maxlength="20" placeholder="如 0901" />
        </el-form-item>
        <el-form-item label="分类名称" prop="categoryName">
          <el-input v-model="addForm.categoryName" maxlength="100" />
        </el-form-item>
        <el-form-item label="上级分类">
          <el-select v-model="addForm.parentCode" clearable filterable style="width: 100%">
            <el-option
              v-for="r in rows"
              :key="r.categoryCode"
              :label="`${r.categoryCode} ${r.categoryName}`"
              :value="r.categoryCode"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="排序号">
          <el-input-number v-model="addForm.sortNo" :min="0" :max="9999" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitAdd">提交</el-button>
      </template>
    </el-dialog>

    <!-- 修改分类 -->
    <el-dialog v-model="updateVisible" title="修改分类" width="440px">
      <el-form ref="updateRef" :model="updateForm" :rules="updateRules" label-width="100px">
        <el-form-item label="分类编码">
          <span class="decp-mono">{{ updateForm.categoryCode }}</span>
        </el-form-item>
        <el-form-item label="分类名称">
          <el-input v-model="updateForm.categoryName" maxlength="100" />
        </el-form-item>
        <el-form-item label="排序号">
          <el-input-number v-model="updateForm.sortNo" :min="0" :max="9999" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="updateForm.status" style="width: 100%">
            <el-option label="有效" value="ACTIVE" />
            <el-option label="失效" value="INVALID" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="updateVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitUpdate">提交</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { productApi } from '@/api'
import { useRecordsStore } from '@/stores/records'
import { newReqId } from '@/utils/format'

interface CategoryRow {
  categoryCode: string
  categoryName: string
  parentCode: string
  sortNo: number
  leafFlag: string
  status: string
}

const records = useRecordsStore()
const loading = ref(false)
const submitting = ref(false)

/** 产品目录里出现过的分类 + 本机新增过的分类。 */
const rows = computed<CategoryRow[]>(() => {
  const map = new Map<string, CategoryRow>()
  for (const r of records.list('category')) {
    map.set(String(r.categoryCode), {
      categoryCode: String(r.categoryCode),
      categoryName: String(r.categoryName ?? ''),
      parentCode: String(r.parentCode ?? ''),
      sortNo: Number(r.sortNo ?? 0),
      leafFlag: String(r.leafFlag ?? '1'),
      status: String(r.status ?? 'ACTIVE'),
    })
  }
  return [...map.values()].sort((a, b) => a.categoryCode.localeCompare(b.categoryCode))
})

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await productApi.query({ pageNum: 1, pageSize: 100 })
    for (const p of res.prodList ?? []) {
      if (!p.categoryCode || records.list('category').some((r) => r.categoryCode === p.categoryCode)) {
        continue
      }
      records.put({
        id: p.categoryCode,
        domain: 'category',
        title: p.categoryCode,
        categoryCode: p.categoryCode,
        categoryName: p.categoryCode,
        parentCode: '',
        sortNo: 0,
        leafFlag: '1',
        status: 'ACTIVE',
        ts: Date.now(),
      })
    }
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    loading.value = false
  }
}

/* ------------------------------------------------------------- 新增 */

const addVisible = ref(false)
const addRef = ref<FormInstance>()
const addForm = reactive({
  categoryCode: '',
  categoryName: '',
  parentCode: '' as string | null,
  sortNo: 0,
})

const addRules: FormRules = {
  categoryCode: [{ required: true, message: '请输入分类编码', trigger: 'blur' }],
  categoryName: [{ required: true, message: '请输入分类名称', trigger: 'blur' }],
}

function openAdd(): void {
  Object.assign(addForm, { categoryCode: '', categoryName: '', parentCode: null, sortNo: 0 })
  addVisible.value = true
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await productApi.addCategory(
      {
        categoryCode: addForm.categoryCode,
        categoryName: addForm.categoryName,
        parentCode: addForm.parentCode || null,
        sortNo: addForm.sortNo,
      },
      newReqId(),
    )
    records.put({
      id: addForm.categoryCode,
      domain: 'category',
      title: addForm.categoryName,
      categoryCode: addForm.categoryCode,
      categoryName: addForm.categoryName,
      parentCode: addForm.parentCode ?? '',
      sortNo: addForm.sortNo,
      leafFlag: res.leafFlag ?? '1',
      status: res.status ?? 'ACTIVE',
      ts: Date.now(),
    })
    ElMessage.success(`分类新增成功（${res.operateResult}）`)
    addVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------- 修改 */

const updateVisible = ref(false)
const updateRef = ref<FormInstance>()
const updateForm = reactive({
  categoryCode: '',
  categoryName: '',
  sortNo: 0,
  status: 'ACTIVE',
})

const updateRules: FormRules = {
  categoryCode: [{ required: true, message: '请输入分类编码', trigger: 'blur' }],
}

function openUpdate(row: CategoryRow): void {
  Object.assign(updateForm, {
    categoryCode: row.categoryCode,
    categoryName: row.categoryName,
    sortNo: row.sortNo,
    status: row.status || 'ACTIVE',
  })
  updateVisible.value = true
}

async function submitUpdate(): Promise<void> {
  if (!updateRef.value) return
  const ok = await updateRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await productApi.updateCategory(
      {
        categoryCode: updateForm.categoryCode,
        categoryName: updateForm.categoryName || null,
        sortNo: updateForm.sortNo,
        status: updateForm.status,
      },
      newReqId(),
    )
    records.patch('category', updateForm.categoryCode, {
      categoryName: updateForm.categoryName,
      sortNo: updateForm.sortNo,
      status: res.status ?? updateForm.status,
      ts: Date.now(),
    })
    ElMessage.success('分类修改成功')
    updateVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>
