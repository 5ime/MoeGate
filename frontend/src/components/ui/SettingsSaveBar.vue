<script setup>
defineProps({
  dirty: { type: Boolean, default: false },
  dirtyText: { type: String, default: '有未保存的修改' },
  hint: { type: String, default: '' },
  saving: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  label: { type: String, default: '保存' },
  savingLabel: { type: String, default: '保存中...' },
});

defineEmits(['save']);
</script>

<template>
  <div class="mt-4 flex flex-wrap items-center justify-end gap-3 border-t border-slate-100 pt-3.5">
    <p class="mr-auto text-[11px] leading-5" :class="dirty ? 'font-medium text-amber-700' : 'text-slate-500'">
      {{ dirty ? dirtyText : hint }}
    </p>
    <button
      type="button"
      class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
      :disabled="disabled || saving"
      @click="$emit('save')"
    >{{ saving ? savingLabel : label }}</button>
  </div>
</template>
