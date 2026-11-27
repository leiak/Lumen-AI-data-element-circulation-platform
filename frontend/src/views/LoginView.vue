<template>
  <div class="decp-login">
    <div class="decp-login-card">
      <h1 class="decp-login-title">数据要素流通平台</h1>
      <p class="decp-login-sub">Data Element Circulation Platform</p>

      <el-form ref="formRef" :model="form" :rules="rules" size="large" @submit.prevent>
        <el-form-item prop="userNo">
          <el-input v-model="form.userNo" placeholder="用户编号" clearable>
            <template #prefix><el-icon><User /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item prop="password">
          <el-input
            v-model="form.password"
            type="password"
            placeholder="密码"
            show-password
            @keyup.enter="handleLogin"
          >
            <template #prefix><el-icon><Lock /></el-icon></template>
          </el-input>
        </el-form-item>
        <el-form-item>
          <el-button
            type="primary"
            style="width: 100%"
            :loading="loading"
            @click="handleLogin"
          >
            登 录
          </el-button>
        </el-form-item>
      </el-form>

      <div class="decp-login-accounts">
        <div style="margin-bottom: 6px">内置演示账号（密码均为 Admin@12345，点击填充）：</div>
        <div v-for="acc in demoAccounts" :key="acc.userNo" class="row" @click="fill(acc.userNo)">
          <span class="decp-mono">{{ acc.userNo }}</span>
          <span>{{ acc.label }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { User, Lock } from '@element-plus/icons-vue'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const route = useRoute()

const formRef = ref<FormInstance>()
const loading = ref(false)

const form = reactive({ userNo: '', password: '' })

const rules: FormRules = {
  userNo: [{ required: true, message: '请输入用户编号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

const demoAccounts = [
  { userNo: 'U000001000001', label: '系统管理员' },
  { userNo: 'U000001000002', label: '合规审查员' },
  { userNo: 'U000001000003', label: '财务经办' },
  { userNo: 'U000001000004', label: '财务复核' },
  { userNo: 'U000001000005', label: '运营管理员' },
  { userNo: 'U000001000006', label: '审计查看员' },
  { userNo: 'U000002000001', label: '供方业务员' },
  { userNo: 'U000003000001', label: '需方业务员' },
]

function fill(userNo: string): void {
  form.userNo = userNo
  form.password = 'Admin@12345'
}

async function handleLogin(): Promise<void> {
  if (!formRef.value) return
  const ok = await formRef.value.validate().catch(() => false)
  if (!ok) return

  loading.value = true
  try {
    const result = await auth.login(form.userNo, form.password)
    if (result.pwdExpireFlag === '1') {
      ElMessage.warning('密码即将到期，请及时修改')
    }
    ElMessage.success('登录成功')
    const redirect = (route.query.redirect as string) || '/'
    await router.push(redirect)
  } catch (e) {
    ElMessage.error((e as Error).message || '登录失败')
  } finally {
    loading.value = false
  }
}
</script>
