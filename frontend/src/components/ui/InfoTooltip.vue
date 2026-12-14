<script setup>
import { onBeforeUnmount, ref, useId } from 'vue';

defineProps({
  text: { type: String, required: true },
  label: { type: String, default: '说明' },
});

const panelId = useId();
const open = ref(false);
const triggerRef = ref(null);
const panelStyle = ref({});
let listening = false;

function updatePosition() {
  const el = triggerRef.value;
  if (!el) return;
  const rect = el.getBoundingClientRect();
  panelStyle.value = {
    top: `${rect.bottom + 6}px`,
    left: `${rect.left + rect.width / 2}px`,
  };
}

function show() {
  updatePosition();
  open.value = true;
  if (listening) return;
  listening = true;
  window.addEventListener('scroll', updatePosition, true);
  window.addEventListener('resize', updatePosition);
}

function hide() {
  open.value = false;
  if (!listening) return;
  listening = false;
  window.removeEventListener('scroll', updatePosition, true);
  window.removeEventListener('resize', updatePosition);
}

onBeforeUnmount(hide);
</script>

<template>
  <button
    ref="triggerRef"
    type="button"
    class="relative inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-slate-400 transition hover:text-slate-600 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-slate-300"
    :aria-label="label"
    :aria-describedby="open ? panelId : undefined"
    @mouseenter="show"
    @mouseleave="hide"
    @focus="show"
    @blur="hide"
  >
    <svg class="h-3.5 w-3.5" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
      <path fill-rule="evenodd" d="M18 10a8 8 0 11-16 0 8 8 0 0116 0zm-7-4a1 1 0 11-2 0 1 1 0 012 0zM9 9a1 1 0 000 2v3a1 1 0 001 1h1a1 1 0 100-2v-3a1 1 0 00-1-1H9z" clip-rule="evenodd" />
    </svg>
  </button>

  <Teleport to="body">
    <span
      v-if="open"
      :id="panelId"
      role="tooltip"
      class="pointer-events-none fixed z-[10050] w-max max-w-[260px] -translate-x-1/2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-left text-[11px] font-normal leading-relaxed text-slate-600 shadow-[0_8px_24px_-12px_rgba(15,23,42,0.35)]"
      :style="panelStyle"
    >
      {{ text }}
    </span>
  </Teleport>
</template>
