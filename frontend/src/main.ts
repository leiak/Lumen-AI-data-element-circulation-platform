import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import {
  Collection,
  Document,
  DocumentChecked,
  EditPen,
  Files,
  Grid,
  Histogram,
  Key,
  Lock,
  Money,
  OfficeBuilding,
  PieChart,
  Sell,
  ShoppingCart,
  Stamp,
  TrendCharts,
  User,
  Van,
} from '@element-plus/icons-vue'
import 'element-plus/dist/index.css'

import App from './App.vue'
import router from './router'
import './styles/main.css'

const app = createApp(App)
// 侧边栏用 <component :is="菜单里的图标名" /> 动态渲染，需全局注册图标组件；
// 只注册用到的图标，避免整包打进产物
const icons = {
  Collection,
  Document,
  DocumentChecked,
  EditPen,
  Files,
  Grid,
  Histogram,
  Key,
  Lock,
  Money,
  OfficeBuilding,
  PieChart,
  Sell,
  ShoppingCart,
  Stamp,
  TrendCharts,
  User,
  Van,
}
for (const [name, component] of Object.entries(icons)) {
  app.component(name, component)
}
app.use(createPinia())
app.use(router)
app.use(ElementPlus, { locale: zhCn })
app.mount('#app')
