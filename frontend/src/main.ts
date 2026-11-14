import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import { reveal } from './lib/reveal'

createApp(App).directive('reveal', reveal).mount('#app')
import('./fonts')
