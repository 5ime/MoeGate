<script setup>
import InfoTooltip from '../ui/InfoTooltip.vue';
import PathDirectoryPicker from './PathDirectoryPicker.vue';

const props = defineProps({
  form: { type: Object, required: true },
});
</script>

<template>
  <div class="panel-card">
    <div class="panel-card-title">
      <svg class="h-[18px] w-[18px] flex-shrink-0 text-slate-500" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M3 4.25A2.25 2.25 0 015.25 2h5.532a2.25 2.25 0 011.591.659l4.418 4.418A2.25 2.25 0 0117.25 8.59V17.75A2.25 2.25 0 0115 20H5.25A2.25 2.25 0 013 17.75V4.25z" clip-rule="evenodd"/></svg>
      <span>部署来源</span>
    </div>

    <div class="segmented-track">
      <div
        class="segmented-thumb"
        :style="{ transform: props.form.source === 'image' ? 'translateX(100%)' : 'translateX(0%)' }"
        aria-hidden="true"
      />
      <button
        type="button"
        class="segmented-btn"
        :class="{ 'segmented-btn-active': props.form.source === 'path' }"
        @click="props.form.source = 'path'"
      >
        路径
      </button>
      <button
        type="button"
        class="segmented-btn"
        :class="{ 'segmented-btn-active': props.form.source === 'image' }"
        @click="props.form.source = 'image'"
      >
        镜像
      </button>
    </div>

    <div v-if="props.form.source === 'path'" class="mt-3">
      <label for="containerPath" class="mb-2 field-label">
        Dockerfile / Compose 路径
        <InfoTooltip text="可浏览白名单目录，或直接填写完整路径" />
      </label>
      <PathDirectoryPicker v-model="props.form.path" input-id="containerPath" />
    </div>

    <div v-else class="mt-3">
      <label for="containerImage" class="mb-2 field-label">
        镜像名称
        <InfoTooltip text="直接拉取运行，跳过构建流程" />
      </label>
      <input
        id="containerImage"
        v-model="props.form.image"
        type="text"
        required
        placeholder="nginx:latest"
        class="field-input px-4 py-3 focus:ring-4 focus:ring-slate-100"
      />
    </div>
  </div>
</template>
