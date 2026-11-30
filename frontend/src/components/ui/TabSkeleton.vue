<script setup>
defineProps({
  label: { type: String, default: '' },
});
</script>

<template>
  <div class="space-y-5" role="status" aria-live="polite">
    <div class="rounded-xl border border-slate-200 p-5 md:p-6">
      <div class="flex items-center justify-between gap-3">
        <div class="w-full max-w-[280px] space-y-2">
          <div class="h-3 w-24 animate-pulse rounded-full bg-slate-100"></div>
          <div class="h-5 w-48 animate-pulse rounded-full bg-slate-100"></div>
        </div>
        <div class="h-8 w-24 animate-pulse rounded-[10px] bg-slate-100"></div>
      </div>
    </div>
    <div class="columns-1 gap-5 md:columns-2 [column-gap:1.25rem]">
      <div
        v-for="index in 4"
        :key="index"
        class="mb-5 break-inside-avoid rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
      >
        <div class="h-4 w-28 animate-pulse rounded-full bg-slate-100"></div>
        <div class="mt-3 h-3 w-full animate-pulse rounded-full bg-slate-100"></div>
        <div class="mt-2 h-3 w-2/3 animate-pulse rounded-full bg-slate-100"></div>
      </div>
    </div>
    <span class="sr-only">{{ label }}加载中</span>
  </div>
</template>
