<script setup>
import { computed } from 'vue';
import { OverlayScrollbarsComponent } from 'overlayscrollbars-vue';
import { createScrollbarOptions, defaultScrollbarOptions } from '../../utils/scrollbar';

const props = defineProps({
  options: { type: Object, default: null },
  defer: { type: [Boolean, Object], default: true },
  element: { type: String, default: 'div' },
});

const mergedOptions = computed(() => (
  props.options ? createScrollbarOptions(props.options) : defaultScrollbarOptions
));
</script>

<template>
  <OverlayScrollbarsComponent
    :element="element"
    :defer="defer"
    :options="mergedOptions"
  >
    <slot />
  </OverlayScrollbarsComponent>
</template>
