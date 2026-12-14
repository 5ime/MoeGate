<script setup>
import InfoTooltip from '../ui/InfoTooltip.vue';

const props = defineProps({
  form: { type: Object, required: true },
});
</script>

<template>
  <div class="panel-card">
    <div class="panel-card-title">
      <svg class="h-[18px] w-[18px] flex-shrink-0 text-slate-500" viewBox="0 0 20 20" fill="currentColor"><path d="M13 7H7v6h6V7z"/><path fill-rule="evenodd" d="M7 2a1 1 0 012 0v1h2V2a1 1 0 112 0v1h2a2 2 0 012 2v2h1a1 1 0 110 2h-1v2h1a1 1 0 110 2h-1v2a2 2 0 01-2 2h-2v1a1 1 0 11-2 0v-1H9v1a1 1 0 11-2 0v-1H5a2 2 0 01-2-2v-2H2a1 1 0 110-2h1V9H2a1 1 0 010-2h1V5a2 2 0 012-2h2V2zM5 5h10v10H5V5z" clip-rule="evenodd"/></svg>
      <span>资源限制</span>
      <span class="optional-badge">可选</span>
    </div>
    <div class="grid grid-cols-3 gap-3 max-lg:grid-cols-1">
      <div>
        <label for="memoryLimit" class="mb-2 field-label">
          内存
          <InfoTooltip text="内存上限，如 512m、2g；留空不限制" />
        </label>
        <input id="memoryLimit" v-model="props.form.memory_limit" type="text" placeholder="512m" class="field-input" />
      </div>
      <div>
        <label for="cpuLimit" class="mb-2 field-label">
          CPU (核)
          <InfoTooltip text="CPU 核数上限，支持小数（如 0.5）；留空不限制" />
        </label>
        <input id="cpuLimit" v-model="props.form.cpu_limit" type="number" step="0.1" min="0" placeholder="1.0" class="field-input" />
      </div>
      <div>
        <label for="cpuShares" class="mb-2 field-label">
          Shares
          <InfoTooltip text="相对权重（默认 1024），仅在 CPU 争用时生效，不是硬上限" />
        </label>
        <input id="cpuShares" v-model="props.form.cpu_shares" type="number" min="0" placeholder="1024" class="field-input" />
      </div>
    </div>
  </div>
</template>
