<script setup>
defineProps({
  modelValue: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  inputId: { type: String, default: '' },
  size: { type: String, default: 'sm' }, // 'sm' | 'md'
});

defineEmits(['update:modelValue']);
</script>

<template>
  <span
    class="relative inline-block shrink-0"
    :class="size === 'md' ? 'h-6 w-11' : 'h-5 w-9'"
  >
    <input
      :id="inputId || undefined"
      class="peer absolute inset-0 z-10 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
      type="checkbox"
      :checked="modelValue"
      :disabled="disabled"
      @change="$emit('update:modelValue', $event.target.checked)"
    />
    <span class="absolute inset-0 rounded-full bg-slate-300 transition peer-checked:bg-slate-900 peer-disabled:opacity-55"></span>
    <span
      class="pointer-events-none absolute rounded-full bg-white shadow-[0_1px_2px_rgba(0,0,0,0.18)] transition"
      :class="size === 'md'
        ? 'left-[3px] top-[3px] h-[18px] w-[18px] peer-checked:translate-x-5'
        : 'left-[2px] top-[2px] h-4 w-4 peer-checked:translate-x-4'"
    ></span>
  </span>
</template>
