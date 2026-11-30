<script setup>
import { onErrorCaptured, ref } from 'vue';

const error = ref(null);
const errorMessage = ref('');

onErrorCaptured((err) => {
  error.value = err;
  errorMessage.value = err?.message || '页面渲染失败';
  // 返回 false 阻止错误继续向上冒泡，避免整页白屏
  return false;
});

function retry() {
  error.value = null;
  errorMessage.value = '';
}

function reload() {
  window.location.reload();
}
</script>

<template>
  <div v-if="error" class="rounded-xl border border-rose-200 bg-rose-50 p-6">
    <p class="text-sm font-semibold text-rose-900">页面渲染出错</p>
    <p class="mt-1 break-all text-[13px] leading-5 text-rose-800">{{ errorMessage }}</p>
    <div class="mt-4 flex flex-wrap gap-2">
      <button
        type="button"
        class="inline-flex h-8 items-center justify-center rounded-[10px] border border-rose-300 bg-white px-3 text-xs font-semibold text-rose-700 transition hover:border-rose-400 hover:bg-rose-100 active:translate-y-[0.5px]"
        @click="retry"
      >重试</button>
      <button
        type="button"
        class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px]"
        @click="reload"
      >刷新页面</button>
    </div>
  </div>
  <slot v-else />
</template>
