<script setup>
import InfoTooltip from '../ui/InfoTooltip.vue';

const props = defineProps({
  form: { type: Object, required: true },
});
</script>

<template>
  <div class="panel-card">
    <div class="panel-card-title">
      <svg class="h-[18px] w-[18px] flex-shrink-0 text-slate-500" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M10 1a4.5 4.5 0 00-4.5 4.5V9H5a2 2 0 00-2 2v6a2 2 0 002 2h10a2 2 0 002-2v-6a2 2 0 00-2-2h-.5V5.5A4.5 4.5 0 0010 1zm3 8V5.5a3 3 0 10-6 0V9h6z" clip-rule="evenodd"/></svg>
      <span>端口分配</span>
      <InfoTooltip text="多服务 Compose 会忽略此处固定映射，改由文件中的 ports 分配" />
    </div>

    <div class="segmented-track mb-3">
      <div
        class="segmented-thumb"
        :style="{ transform: props.form.port_mode === 'fixed' ? 'translateX(100%)' : 'translateX(0%)' }"
        aria-hidden="true"
      />
      <button
        type="button"
        class="segmented-btn"
        :class="{ 'segmented-btn-active': props.form.port_mode === 'random' }"
        @click="props.form.port_mode = 'random'"
      >
        随机分配
      </button>
      <button
        type="button"
        class="segmented-btn"
        :class="{ 'segmented-btn-active': props.form.port_mode === 'fixed' }"
        @click="props.form.port_mode = 'fixed'"
      >
        固定映射
      </button>
    </div>

    <div v-if="props.form.port_mode === 'fixed'">
      <label for="portMappings" class="mb-2 field-label">
        固定端口映射
        <InfoTooltip text="格式 host:container 或 host:container/tcp|udp，多个用逗号分隔" />
      </label>
      <input id="portMappings" v-model="props.form.port_mappings_text" type="text" placeholder="8080:80,8443:443" class="field-input" />
    </div>

    <div v-else class="grid grid-cols-2 gap-4 max-md:grid-cols-1">
      <div>
        <label for="minPort" class="mb-2 field-label">
          最小端口
          <InfoTooltip text="在此范围内自动挑选可用宿主机端口，并受平台全局上下限约束" />
        </label>
        <input id="minPort" v-model="props.form.min_port" type="number" min="1024" max="65535" placeholder="20000" class="field-input" />
      </div>
      <div>
        <label for="maxPort" class="mb-2 field-label">
          最大端口
          <InfoTooltip text="须大于最小端口；与固定映射互斥" />
        </label>
        <input id="maxPort" v-model="props.form.max_port" type="number" min="1024" max="65535" placeholder="30000" class="field-input" />
      </div>
    </div>
  </div>
</template>
