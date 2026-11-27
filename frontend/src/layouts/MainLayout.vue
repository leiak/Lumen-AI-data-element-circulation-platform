<template>
  <el-container class="decp-layout">
    <el-aside :width="collapsed ? '64px' : '224px'" class="decp-aside">
      <div class="decp-logo">
        <span class="logo-mark">数</span>
        <span v-show="!collapsed">数据要素流通平台</span>
      </div>
      <el-menu
        :default-active="activePath"
        :collapse="collapsed"
        :collapse-transition="false"
        background-color="#1f2d3d"
        text-color="#bfcbd9"
        active-text-color="#fff"
        router
      >
        <template v-for="group in menuGroups" :key="group.title">
          <el-sub-menu :index="group.title">
            <template #title>
              <el-icon><component :is="group.icon" /></el-icon>
              <span>{{ group.title }}</span>
            </template>
            <el-menu-item v-for="item in group.items" :key="item.path" :index="item.path">
              <el-icon><component :is="item.icon" /></el-icon>
              <template #title>{{ item.title }}</template>
            </el-menu-item>
          </el-sub-menu>
        </template>
      </el-menu>
    </el-aside>

    <el-container>
      <el-header class="decp-header">
        <div style="display: flex; align-items: center; gap: 14px">
          <el-icon style="cursor: pointer" @click="collapsed = !collapsed">
            <Expand v-if="collapsed" />
            <Fold v-else />
          </el-icon>
          <el-breadcrumb separator="/">
            <el-breadcrumb-item>{{ currentGroup }}</el-breadcrumb-item>
            <el-breadcrumb-item>{{ currentTitle }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="decp-header-right">
          <el-tag class="role-tag" size="small">{{ auth.roleLabel }}</el-tag>
          <span style="color: #606266; font-size: 13px">
            {{ auth.userNo }} · 组织 {{ auth.orgNo }}
          </span>
          <el-button link type="primary" @click="handleLogout">退出</el-button>
        </div>
      </el-header>

      <el-main class="decp-main">
        <router-view v-slot="{ Component }">
          <keep-alive :max="4">
            <component :is="Component" :key="route.path" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import { Fold, Expand } from '@element-plus/icons-vue'
import { routes } from '@/router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const collapsed = ref(false)

/** 侧边栏菜单：按角色过滤后按分组聚合。 */
const menuGroups = computed(() => {
  const layout = routes.find((r) => r.path === '/')
  const children = layout?.children ?? []
  const groups = new Map<string, { title: string; icon: string; items: { path: string; title: string; icon: string }[] }>()
  for (const child of children) {
    const meta = child.meta
    if (!meta?.group || !meta.title) continue
    const roles = meta.roles ?? []
    if (roles.length && !roles.includes(auth.roleCode)) continue
    if (!groups.has(meta.group)) {
      groups.set(meta.group, { title: meta.group, icon: meta.icon ?? 'Menu', items: [] })
    }
    groups.get(meta.group)!.items.push({
      // 必须是绝对路径：el-menu router 模式按 index 直接 router.push(index)，
      // 传相对路径会相对当前地址解析（如 /product/user），落到 404。
      path: '/' + child.path,
      title: meta.title,
      icon: meta.icon ?? 'Menu',
    })
  }
  return [...groups.values()]
})

const activePath = computed(() => route.path)

const currentMeta = computed(() => {
  const layout = routes.find((r) => r.path === '/')
  // 子路由 path 是相对 '/' 的（product/catalog），与地址栏里的绝对路径比较时要补斜杠
  const child = layout?.children?.find((c) => '/' + c.path === route.path)
  return child?.meta ?? {}
})

const currentTitle = computed(() => currentMeta.value.title ?? '')
const currentGroup = computed(() => currentMeta.value.group ?? '')

async function handleLogout(): Promise<void> {
  try {
    await ElMessageBox.confirm('确认退出登录？', '提示', { type: 'warning' })
    auth.logout()
    router.push({ name: 'login' })
  } catch {
    /* 用户取消 */
  }
}
</script>
