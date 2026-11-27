<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">产品登记</h2>
        <p class="decp-page-desc">
          I-PROD-001 登记 / I-PROD-002 样本上传 / I-PROD-004 变更 / I-PROD-005 下架归档
        </p>
      </div>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      登记五要素缺一不可（名称、分类、分级、来源说明、样本路径），且分类须为叶子节点、
      该分级须有生效中的分级策略、供方组织须已实名；登记成功后产品自动送审并置为待审。
    </el-alert>

    <el-row :gutter="16">
      <el-col :span="10">
        <div class="decp-card">
          <div class="decp-toolbar"><strong>登记新产品</strong></div>
          <el-form ref="addRef" :model="addForm" :rules="addRules" label-width="100px">
            <el-form-item label="产品名称" prop="prodName">
              <el-input v-model="addForm.prodName" maxlength="200" />
            </el-form-item>
            <el-form-item label="产品形态" prop="prodForm">
              <el-select v-model="addForm.prodForm" style="width: 100%">
                <el-option v-for="(m, code) in PROD_FORM" :key="code" :label="m.label" :value="code" />
              </el-select>
            </el-form-item>
            <el-form-item label="分类编码" prop="categoryCode">
              <el-select
                v-model="addForm.categoryCode"
                filterable
                allow-create
                default-first-option
                placeholder="选择或输入叶子分类编码"
                style="width: 100%"
              >
                <el-option v-for="c in categoryOptions" :key="c" :label="c" :value="c" />
              </el-select>
            </el-form-item>
            <el-form-item label="数据分级" prop="grade">
              <el-select v-model="addForm.grade" style="width: 100%">
                <el-option v-for="(m, code) in GRADE" :key="code" :label="m.label" :value="code" />
              </el-select>
            </el-form-item>
            <el-form-item label="来源说明" prop="sourceDesc">
              <el-input v-model="addForm.sourceDesc" type="textarea" :rows="3" maxlength="2000" />
            </el-form-item>
            <el-form-item label="样本路径" prop="samplePath">
              <el-input v-model="addForm.samplePath" maxlength="500" placeholder="样本文件路径或 URL" />
              <el-button link type="primary" @click="uploadVisible = true">上传样本文件</el-button>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="submitting" @click="submitAdd">提交登记</el-button>
              <el-button @click="resetAdd">重置</el-button>
            </el-form-item>
          </el-form>
        </div>

        <div class="decp-card">
          <div class="decp-toolbar"><strong>上传样本（I-PROD-002）</strong></div>
          <el-upload
            :auto-upload="false"
            :limit="1"
            :on-change="onFileChange"
            :on-remove="onFileRemove"
            accept="*"
          >
            <el-button>选择文件</el-button>
            <template #tip>
              <div class="el-upload__tip">上传后返回 samplePath，回填到登记表单后提交登记。</div>
            </template>
          </el-upload>
          <div v-if="uploadResult" class="decp-upload-result">
            已上传：<span class="decp-mono">{{ uploadResult.samplePath }}</span>
          </div>
        </div>
      </el-col>

      <el-col :span="14">
        <div class="decp-card">
          <div class="decp-toolbar">
            <strong>我的产品</strong>
            <div class="grow" />
            <el-button link type="primary" @click="load">刷新</el-button>
          </div>

          <el-table v-loading="loading" :data="rows" border stripe>
            <el-table-column prop="prodNo" label="产品编号" width="140" />
            <el-table-column prop="prodName" label="产品名称" min-width="160" show-overflow-tooltip />
            <el-table-column label="分级" width="90">
              <template #default="{ row }">{{ meta(GRADE, row.grade).label }}</template>
            </el-table-column>
            <el-table-column prop="versionNo" label="版本" width="70" />
            <el-table-column label="状态" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="meta(PRODUCT_STATUS, row.status).type">
                  {{ meta(PRODUCT_STATUS, row.status).label }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="updTime" label="最近变更" width="170" />
            <el-table-column label="操作" width="170" fixed="right">
              <template #default="{ row }">
                <el-button link type="primary" @click="openUpdate(row)">变更</el-button>
                <el-button link type="warning" @click="openFreeze(row)">下架</el-button>
                <el-button link type="danger" @click="openFreeze(row, 'ARCHIVE')">归档</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-col>
    </el-row>

    <!-- 样本上传 -->
    <el-dialog v-model="uploadVisible" title="上传样本文件" width="440px">
      <el-upload
        :auto-upload="false"
        :limit="1"
        :on-change="onFileChange"
        :on-remove="onFileRemove"
        accept="*"
      >
        <el-button>选择文件</el-button>
      </el-upload>
      <template #footer>
        <el-button @click="uploadVisible = false">关闭</el-button>
        <el-button type="primary" :loading="submitting" @click="doUpload">上传</el-button>
      </template>
    </el-dialog>

    <!-- 产品变更 -->
    <el-dialog v-model="updateVisible" title="产品变更（升版重审）" width="500px">
      <el-form ref="updateRef" :model="updateForm" :rules="updateRules" label-width="110px">
        <el-form-item label="产品编号">
          <span class="decp-mono">{{ updateForm.prodNo }}（当前版本 {{ updateForm.versionNo }}）</span>
        </el-form-item>
        <el-form-item label="变更类型" prop="changeType">
          <el-select v-model="updateForm.changeType" style="width: 100%">
            <el-option label="信息变更" value="INFO_CHANGE" />
            <el-option label="挂牌发布" value="LISTING_PUBLISH" />
            <el-option label="审查驳回整改" value="REVIEW_REJECT" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="updateForm.changeType === 'INFO_CHANGE'" label="产品名称">
          <el-input v-model="updateForm.prodName" maxlength="200" />
        </el-form-item>
        <el-form-item v-if="updateForm.changeType === 'INFO_CHANGE'" label="来源说明">
          <el-input v-model="updateForm.sourceDesc" type="textarea" :rows="2" maxlength="2000" />
        </el-form-item>
        <el-form-item v-if="updateForm.changeType === 'INFO_CHANGE'" label="分级">
          <el-select v-model="updateForm.grade" style="width: 100%">
            <el-option v-for="(m, code) in GRADE" :key="code" :label="m.label" :value="code" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="updateForm.changeType === 'INFO_CHANGE'" label="样本路径">
          <el-input v-model="updateForm.samplePath" maxlength="500" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="updateVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="submitUpdate">提交变更</el-button>
      </template>
    </el-dialog>

    <!-- 下架 / 归档 -->
    <el-dialog v-model="freezeVisible" title="产品下架" width="440px">
      <el-form label-width="100px">
        <el-form-item label="产品编号">
          <span class="decp-mono">{{ freezeForm.prodNo }}</span>
        </el-form-item>
        <el-form-item label="操作">
          <el-select v-model="freezeForm.operateType" style="width: 100%">
            <el-option label="下架（暂停交易）" value="SUSPEND" />
            <el-option label="恢复上架" value="RESUME" />
            <el-option label="归档（不可恢复）" value="ARCHIVE" />
          </el-select>
        </el-form-item>
        <el-form-item label="原因" required>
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
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules, type UploadFile } from 'element-plus'
import { productApi } from '@/api'
import type { ProductItem } from '@/api/types'
import { GRADE, PROD_FORM, PRODUCT_STATUS, meta, newReqId } from '@/utils/format'

const rows = ref<ProductItem[]>([])
const loading = ref(false)
const submitting = ref(false)
const categoryOptions = ref<string[]>([])

const uploadVisible = ref(false)
const pickedFile = ref<File | null>(null)
const uploadResult = ref<{ samplePath: string } | null>(null)

/* ------------------------------------------------------------ 登记表单 */

const addRef = ref<FormInstance>()
const addForm = reactive({
  prodName: '',
  prodForm: 'DATASET',
  categoryCode: '',
  grade: 'L1',
  sourceDesc: '',
  samplePath: '',
})

const addRules: FormRules = {
  prodName: [{ required: true, message: '请输入产品名称', trigger: 'blur' }],
  prodForm: [{ required: true, message: '请选择产品形态', trigger: 'change' }],
  categoryCode: [{ required: true, message: '请填写叶子分类编码', trigger: 'change' }],
  grade: [{ required: true, message: '请选择分级', trigger: 'change' }],
  sourceDesc: [{ required: true, message: '请输入来源说明', trigger: 'blur' }],
  samplePath: [{ required: true, message: '请填写或上传样本路径', trigger: 'blur' }],
}

function resetAdd(): void {
  Object.assign(addForm, {
    prodName: '',
    prodForm: 'DATASET',
    categoryCode: '',
    grade: 'L1',
    sourceDesc: '',
    samplePath: '',
  })
  addRef.value?.clearValidate()
}

async function submitAdd(): Promise<void> {
  if (!addRef.value) return
  const ok = await addRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await productApi.add({ ...addForm }, newReqId())
    ElMessage.success(
      `登记成功：产品 ${res.prodNo}，状态 ${res.status}${res.reviewNo ? `，审查单 ${res.reviewNo}` : ''}`,
    )
    resetAdd()
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------ 样本上传 */

function onFileChange(file: UploadFile): void {
  pickedFile.value = file.raw ?? null
}

function onFileRemove(): void {
  pickedFile.value = null
}

async function doUpload(): Promise<void> {
  if (!pickedFile.value) {
    ElMessage.warning('请先选择文件')
    return
  }
  submitting.value = true
  try {
    const res = await productApi.upload(pickedFile.value)
    uploadResult.value = { samplePath: res.samplePath }
    addForm.samplePath = res.samplePath
    ElMessage.success(`上传成功：${res.samplePath}`)
    uploadVisible.value = false
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* ------------------------------------------------------------ 列表加载 */

async function load(): Promise<void> {
  loading.value = true
  try {
    const res = await productApi.query({ pageNum: 1, pageSize: 100 })
    rows.value = res.prodList ?? []
    const cats = new Set<string>()
    for (const p of rows.value) if (p.categoryCode) cats.add(p.categoryCode)
    categoryOptions.value = [...cats]
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    loading.value = false
  }
}

/* -------------------------------------------------------------- 变更 */

const updateVisible = ref(false)
const updateRef = ref<FormInstance>()
const updateForm = reactive({
  prodNo: '',
  versionNo: 1,
  changeType: 'INFO_CHANGE',
  prodName: '',
  sourceDesc: '',
  grade: 'L1',
  samplePath: '',
})

const updateRules: FormRules = {
  changeType: [{ required: true, message: '请选择变更类型', trigger: 'change' }],
}

function openUpdate(row: ProductItem): void {
  Object.assign(updateForm, {
    prodNo: row.prodNo,
    versionNo: row.versionNo,
    changeType: 'INFO_CHANGE',
    prodName: row.prodName,
    sourceDesc: '',
    grade: row.grade,
    samplePath: row.samplePath ?? '',
  })
  updateVisible.value = true
}

async function submitUpdate(): Promise<void> {
  if (!updateRef.value) return
  const ok = await updateRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    const res = await productApi.update(
      {
        prodNo: updateForm.prodNo,
        changeType: updateForm.changeType,
        versionNo: updateForm.versionNo,
        prodName: updateForm.prodName || null,
        sourceDesc: updateForm.sourceDesc || null,
        grade: updateForm.grade || null,
        samplePath: updateForm.samplePath || null,
      },
      newReqId(),
    )
    ElMessage.success(`变更成功，产品版本 ${res.versionNo}`)
    updateVisible.value = false
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

/* --------------------------------------------------------- 下架 / 归档 */

const freezeVisible = ref(false)
const freezeForm = reactive({ prodNo: '', operateType: 'SUSPEND', reason: '' })

function openFreeze(row: ProductItem, operateType = 'SUSPEND'): void {
  Object.assign(freezeForm, { prodNo: row.prodNo, operateType, reason: '' })
  freezeVisible.value = true
}

async function submitFreeze(): Promise<void> {
  if (!freezeForm.reason.trim()) {
    ElMessage.warning('请填写原因')
    return
  }
  submitting.value = true
  try {
    const res = await productApi.freeze(
      {
        prodNo: freezeForm.prodNo,
        operateType: freezeForm.operateType,
        reason: freezeForm.reason,
      },
      newReqId(),
    )
    ElMessage.success(`操作成功，产品状态 ${res.status}（挂牌影响 ${res.listingEffect}）`)
    freezeVisible.value = false
    void load()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}

onMounted(load)
</script>
