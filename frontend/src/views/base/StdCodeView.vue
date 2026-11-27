<template>
  <div>
    <div class="decp-page-header">
      <div>
        <h2 class="decp-page-title">字典维护</h2>
        <p class="decp-page-desc">
          I-USER-009 字典维护（codeType + codeValue 定位，失效不物理删除）
        </p>
      </div>
    </div>

    <el-alert type="info" :closable="false" show-icon class="decp-hint">
      后端字典维护接口只有写入、没有查询回读，因此本页左侧只提供录入表单，
      右侧列出系统各业务域在用的字典类型作为参照。
    </el-alert>

    <el-row :gutter="16">
      <el-col :span="12">
        <div class="decp-card">
          <div class="decp-toolbar"><strong>新增 / 修改字典项</strong></div>
          <el-form ref="formRef" :model="form" :rules="rules" label-width="100px">
            <el-form-item label="字典类型" prop="codeType">
              <el-select
                v-model="form.codeType"
                filterable
                allow-create
                default-first-option
                placeholder="选择或输入字典类型"
                style="width: 100%"
              >
                <el-option v-for="t in codeTypes" :key="t" :label="t" :value="t" />
              </el-select>
            </el-form-item>
            <el-form-item label="字典值" prop="codeValue">
              <el-input v-model="form.codeValue" maxlength="50" placeholder="如 ACTIVE / L1 / DATASET" />
            </el-form-item>
            <el-form-item label="字典名称" prop="codeName">
              <el-input v-model="form.codeName" maxlength="200" />
            </el-form-item>
            <el-form-item label="排序号">
              <el-input-number v-model="form.sortNo" :min="0" :max="9999" />
            </el-form-item>
            <el-form-item label="状态">
              <el-radio-group v-model="form.status">
                <el-radio value="ACTIVE">有效</el-radio>
                <el-radio value="INVALID">失效</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item label="备注">
              <el-input v-model="form.remark" type="textarea" :rows="2" maxlength="500" />
            </el-form-item>
            <el-form-item>
              <el-button type="primary" :loading="submitting" @click="submit">保存</el-button>
              <el-button @click="reset">重置</el-button>
            </el-form-item>
          </el-form>
        </div>
      </el-col>

      <el-col :span="12">
        <div class="decp-card">
          <div class="decp-toolbar"><strong>系统在用字典类型</strong></div>
          <el-table :data="codeTypeRows" border size="small">
            <el-table-column prop="codeType" label="字典类型" width="160" />
            <el-table-column prop="desc" label="说明" min-width="220" />
            <el-table-column prop="samples" label="常用取值" min-width="200" />
          </el-table>
        </div>
      </el-col>
    </el-row>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { userApi } from '@/api'
import { newReqId } from '@/utils/format'

const codeTypeRows = [
  { codeType: 'USER_STATUS', desc: '用户状态', samples: 'ACTIVE / LOCKED / INVALID' },
  { codeType: 'ORG_TYPE', desc: '组织类型', samples: 'SUPPLIER / BUYER / OPERATOR' },
  { codeType: 'DATA_SCOPE', desc: '数据范围', samples: 'ALL / ORG / SELF' },
  { codeType: 'PROD_FORM', desc: '产品形态', samples: 'DATASET / API / REPORT' },
  { codeType: 'PROD_GRADE', desc: '数据分级', samples: 'L1 / L2 / L3 / L4' },
  { codeType: 'PROD_STATUS', desc: '产品状态', samples: 'DRAFT / PENDING / ACTIVE / SUSPENDED / INVALID' },
  { codeType: 'PAY_CHANNEL', desc: '支付渠道', samples: 'WECHAT / ALIPAY / BANK' },
  { codeType: 'DELIVERY_MODE', desc: '交付方式', samples: 'API / FILE' },
  { codeType: 'BIZ_DOMAIN', desc: '业务域', samples: '01 / 03 / 08 / 09' },
  { codeType: 'ACTION_TYPE', desc: '审计动作', samples: 'ADD / UPDATE / DELETE / AUDIT / EXPORT / PAY / SPLIT' },
]

const codeTypes = codeTypeRows.map((r) => r.codeType)

const formRef = ref<FormInstance>()
const submitting = ref(false)

const form = reactive({
  codeType: '',
  codeValue: '',
  codeName: '',
  sortNo: 0,
  status: 'ACTIVE',
  remark: '',
})

const rules: FormRules = {
  codeType: [{ required: true, message: '请输入字典类型', trigger: 'blur' }],
  codeValue: [{ required: true, message: '请输入字典值', trigger: 'blur' }],
  codeName: [{ required: true, message: '请输入字典名称', trigger: 'blur' }],
}

function reset(): void {
  Object.assign(form, {
    codeType: '',
    codeValue: '',
    codeName: '',
    sortNo: 0,
    status: 'ACTIVE',
    remark: '',
  })
  formRef.value?.clearValidate()
}

async function submit(): Promise<void> {
  if (!formRef.value) return
  const ok = await formRef.value.validate().catch(() => false)
  if (!ok) return
  submitting.value = true
  try {
    await userApi.updateStdCode(
      {
        codeType: form.codeType,
        codeValue: form.codeValue,
        codeName: form.codeName,
        sortNo: form.sortNo,
        status: form.status,
        remark: form.remark || null,
      },
      newReqId(),
    )
    ElMessage.success('字典项保存成功')
    reset()
  } catch (e) {
    ElMessage.error((e as Error).message)
  } finally {
    submitting.value = false
  }
}
</script>
