<script setup>
defineProps({
  label: { type: String, required: true },
  value: { type: String, default: '' },
  mono: { type: Boolean, default: false },
  muted: { type: Boolean, default: false },
});
</script>

<template>
  <div class="flex items-start justify-between gap-3">
    <span class="text-[12px] font-medium text-slate-500">{{ label }}</span>
    <span
      class="max-w-[65%] break-all text-right text-[12px] font-semibold"
      :class="[
        mono ? 'font-mono' : '',
        muted ? 'text-slate-500' : 'text-slate-800',
      ]"
    >{{ value }}</span>
  </div>
</template>
