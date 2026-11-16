import { createApp } from 'vue'
import './style.css'
import './lib/theme'   // 最先设好 data-theme，避免首屏闪一下深色
import App from './App.vue'
import { reveal } from './lib/reveal'

createApp(App).directive('reveal', reveal).mount('#app')
import('./fonts')
