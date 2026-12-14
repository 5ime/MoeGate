<script setup>
import { useId } from 'vue';
import ToggleSwitch from './ToggleSwitch.vue';

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  label: { type: String, required: true },
  description: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  /** card：网格紧凑；row：通栏左右布局 */
  layout: { type: String, default: 'row' }, // 'card' | 'row'
  inputId: { type: String, default: '' },
});

defineEmits(['update:modelValue']);

const autoId = useId();
const switchId = props.inputId || autoId;
</script>

<template>
  <label
    class="rounded-xl border bg-white transition"
    :class="[
      disabled ? 'cursor-not-allowed opacity-55' : 'cursor-pointer hover:border-slate-300',
      modelValue ? 'border-slate-900/20 ring-1 ring-slate-900/5' : 'border-slate-200',
      layout === 'card' ? 'block px-3.5 py-3' : 'flex items-center justify-between gap-4 px-3.5 py-3',
    ]"
  >
    <template v-if="layout === 'card'">
      <div class="flex items-center justify-between gap-2">
        <p class="truncate text-sm font-medium text-slate-900">{{ label }}</p>
        <ToggleSwitch
          :model-value="modelValue"
          :disabled="disabled"
          :input-id="switchId"
          @update:modelValue="$emit('update:modelValue', $event)"
        />
      </div>
      <p v-if="description" class="mt-1.5 text-[11px] leading-4 text-slate-500">{{ description }}</p>
    </template>

    <template v-else>
      <div class="min-w-0">
        <p class="text-sm font-medium text-slate-900">{{ label }}</p>
        <p v-if="description" class="mt-0.5 text-[11px] leading-4 text-slate-500">{{ description }}</p>
      </div>
      <ToggleSwitch
        :model-value="modelValue"
        :disabled="disabled"
        :input-id="switchId"
        size="md"
        @update:modelValue="$emit('update:modelValue', $event)"
      />
    </template>
  </label>
</template>
