import './theme/boot'
import './theme/tokens.css'
import './styles.css'

import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { bootTheme } from './theme'

// 主题已在 theme/boot 里落位；这里补上"跟随系统"的监听与状态同步
bootTheme()

const app = createApp(App)
app.use(createPinia())
app.use(router)
app.mount('#app')
