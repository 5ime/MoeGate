import { createApp } from 'vue';
import { createPinia } from 'pinia';
import { OverlayScrollbars } from 'overlayscrollbars';
import App from './App.vue';
import 'overlayscrollbars/overlayscrollbars.css';
import 'uplot/dist/uPlot.min.css';
import './styles.css';
import { defaultScrollbarOptions, ensureScrollbarPlugins } from './utils/scrollbar';

ensureScrollbarPlugins();
createApp(App).use(createPinia()).mount('#app');
OverlayScrollbars(document.body, defaultScrollbarOptions);
