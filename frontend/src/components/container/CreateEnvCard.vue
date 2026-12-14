<script setup>
import KeyValueLinesEditor from '../KeyValueLinesEditor.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';

const props = defineProps({
  form: { type: Object, required: true },
  validateEnvFormat: { type: Function, required: true },
});
</script>

<template>
  <div class="panel-card">
    <div class="panel-card-title">
      <svg class="h-[18px] w-[18px] flex-shrink-0 text-slate-500" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M2 4.75A.75.75 0 012.75 4h14.5a.75.75 0 010 1.5H2.75A.75.75 0 012 4.75zm7 10.5a.75.75 0 01.75-.75h7.5a.75.75 0 010 1.5h-7.5a.75.75 0 01-.75-.75zM2 10a.75.75 0 01.75-.75h14.5a.75.75 0 010 1.5H2.75A.75.75 0 012 10z" clip-rule="evenodd"/></svg>
      <span>环境变量</span>
      <InfoTooltip text="每行一个 key=value（也支持 key: value）；Compose 可用 FLAG 或自定义槽位注入" />
      <span class="optional-badge">可选</span>
      <button
        type="button"
        class="ml-auto inline-flex h-8 items-center justify-center gap-1.5 rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px]"
        @click="props.validateEnvFormat()"
      >
        检测格式
      </button>
    </div>
    <KeyValueLinesEditor
      v-model="props.form.envText"
      :rows="5"
      validate-text=""
      placeholder="例如&#10;DEBUG=true&#10;NODE_ENV=production"
    />
  </div>
</template>
