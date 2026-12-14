<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { listBuildPaths } from '../../api/client';
import { useUiStore } from '../../stores/uiStore';

const props = defineProps({
  modelValue: { type: String, default: '' },
  inputId: { type: String, default: 'containerPath' },
});

const emit = defineEmits(['update:modelValue']);

const uiStore = useUiStore();
const rootEl = ref(null);
const open = ref(false);
const loading = ref(false);
const failed = ref(false);
const listing = ref(null);
const browseRel = ref('');
const searchQuery = ref('');
const highlightIndex = ref(-1);
let searchTimer = 0;
let loadSeq = 0;

const dirs = computed(() => listing.value?.directories || []);
const crumbs = computed(() => listing.value?.crumbs || [{ name: '根目录', relative_path: '' }]);
const searching = computed(() => Boolean(searchQuery.value.trim()));
const canUseCurrent = computed(() => Boolean(listing.value?.deployable) && !searching.value);
const listKey = computed(() => (searching.value ? `q:${searchQuery.value.trim()}` : `b:${browseRel.value}`));
const statusText = computed(() => {
  if (failed.value) return '加载失败，请重试';
  if (!dirs.value.length && !loading.value) {
    return searching.value ? '没有匹配的目录' : '没有子目录';
  }
  return '';
});

async function load(rel = '', q = '') {
  const seq = ++loadSeq;
  loading.value = true;
  failed.value = false;
  try {
    const data = (await listBuildPaths(rel, q))?.data || null;
    if (seq !== loadSeq) return;
    listing.value = data;
    if (!q) browseRel.value = data?.relative_path || '';
    highlightIndex.value = data?.directories?.length ? 0 : -1;
  } catch (error) {
    if (seq !== loadSeq) return;
    failed.value = true;
    uiStore.showMessage(error.message || '加载目录失败', 'error');
  } finally {
    if (seq === loadSeq) loading.value = false;
  }
}

function pick(path) {
  if (!path) return;
  emit('update:modelValue', path);
  open.value = false;
  highlightIndex.value = -1;
}

function browse(rel = '') {
  searchQuery.value = '';
  load(rel);
}

function activate(entry) {
  if (!entry) return;
  if (entry.has_children) browse(entry.relative_path || '');
  else pick(entry.path);
}

function openPanel() {
  open.value = true;
  if (!listing.value && !loading.value) load(browseRel.value || '');
}

function onSearchInput(event) {
  searchQuery.value = event.target.value;
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(() => {
    const q = searchQuery.value.trim();
    load(q ? '' : browseRel.value || '', q);
  }, 160);
}

function onKeydown(event) {
  if (!open.value) {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      openPanel();
    }
    return;
  }
  if (event.key === 'Escape') {
    event.preventDefault();
    open.value = false;
    return;
  }
  if (!dirs.value.length) return;
  if (event.key === 'ArrowDown') {
    event.preventDefault();
    highlightIndex.value = Math.min(highlightIndex.value + 1, dirs.value.length - 1);
  } else if (event.key === 'ArrowUp') {
    event.preventDefault();
    highlightIndex.value = Math.max(highlightIndex.value - 1, 0);
  } else if (event.key === 'Enter' && highlightIndex.value >= 0) {
    event.preventDefault();
    activate(dirs.value[highlightIndex.value]);
  }
}

function onDocPointerDown(event) {
  if (!rootEl.value?.contains(event.target)) open.value = false;
}

onMounted(() => document.addEventListener('pointerdown', onDocPointerDown));
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointerDown);
  window.clearTimeout(searchTimer);
});
</script>

<template>
  <div ref="rootEl" class="relative">
    <input
      :id="inputId"
      :value="modelValue"
      type="text"
      required
      autocomplete="off"
      placeholder="填写路径，或点此浏览白名单目录"
      class="field-input px-4 py-3 focus:ring-4 focus:ring-slate-100"
      @focus="openPanel"
      @input="emit('update:modelValue', $event.target.value)"
      @keydown="onKeydown"
    />

    <Transition name="path-picker">
      <div
        v-if="open"
        class="absolute z-20 mt-1.5 w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_12px_32px_-16px_rgba(15,23,42,0.35)]"
      >
        <div class="relative border-b border-slate-100 p-2">
          <svg class="pointer-events-none absolute left-4 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true">
            <path fill-rule="evenodd" d="M9 3.5a5.5 5.5 0 100 11 5.5 5.5 0 000-11zM2 9a7 7 0 1112.452 4.391l3.328 3.329a.75.75 0 11-1.06 1.06l-3.329-3.328A7 7 0 012 9z" clip-rule="evenodd" />
          </svg>
          <input
            :value="searchQuery"
            type="text"
            autocomplete="off"
            placeholder="搜索目录名"
            class="w-full rounded-lg border border-slate-200 bg-slate-50 py-2 pl-8 pr-3 text-xs text-slate-800 outline-none transition focus:border-slate-400 focus:bg-white"
            @mousedown.stop
            @input="onSearchInput"
          />
        </div>

        <div class="flex min-h-[34px] items-center gap-2 border-b border-slate-100 px-2.5 py-1.5">
          <nav v-if="!searching" class="min-w-0 flex-1 truncate text-[11px] text-slate-500" aria-label="目录路径">
            <template v-for="(crumb, i) in crumbs" :key="crumb.relative_path">
              <span v-if="i" class="mx-1 text-slate-300">/</span>
              <button
                type="button"
                class="rounded px-0.5 transition hover:text-slate-800 disabled:font-medium disabled:text-slate-700"
                :disabled="loading || i === crumbs.length - 1"
                @mousedown.prevent="browse(crumb.relative_path)"
              >{{ crumb.name }}</button>
            </template>
          </nav>
          <span v-else class="min-w-0 flex-1 text-[11px] text-slate-500">搜索结果</span>
          <button
            v-if="canUseCurrent"
            type="button"
            class="shrink-0 rounded-md px-2 py-0.5 text-[10px] font-medium text-emerald-700 transition hover:bg-emerald-50 disabled:opacity-50"
            :disabled="loading"
            @mousedown.prevent="pick(listing.path)"
          >选用当前</button>
        </div>

        <div class="relative min-h-[52px]">
          <div
            class="transition-opacity duration-150"
            :class="loading && listing ? 'pointer-events-none opacity-45' : 'opacity-100'"
          >
            <p v-if="statusText && !dirs.length" class="px-3 py-3 text-xs text-slate-500">{{ statusText }}</p>
            <Transition name="path-list" mode="out-in">
              <ul v-if="dirs.length" :key="listKey" class="max-h-60 overflow-y-auto py-1">
                <li v-for="(entry, index) in dirs" :key="entry.path">
                  <button
                    type="button"
                    class="flex w-full items-center gap-2 px-3 py-2 text-left transition-colors"
                    :class="index === highlightIndex ? 'bg-slate-50' : 'hover:bg-slate-50'"
                    :title="entry.path"
                    @mousedown.prevent="activate(entry)"
                    @mouseenter="highlightIndex = index"
                  >
                    <span class="min-w-0 flex-1 truncate text-xs font-medium text-slate-800">
                      {{ searching ? entry.relative_path : entry.name }}
                    </span>
                    <span
                      v-if="entry.deployable"
                      class="shrink-0 text-[10px] text-emerald-600"
                    >{{ entry.has_compose ? 'Compose' : 'Dockerfile' }}</span>
                    <span v-if="entry.has_children" class="shrink-0 text-slate-300" aria-hidden="true">›</span>
                  </button>
                </li>
              </ul>
            </Transition>
          </div>
          <p
            v-if="loading && !listing"
            class="absolute inset-0 flex items-center px-3 text-xs text-slate-500"
          >加载中…</p>
        </div>

        <p v-if="listing?.truncated" class="border-t border-slate-100 px-3 py-1.5 text-[11px] text-amber-700">
          仅显示部分结果
        </p>
      </div>
    </Transition>
  </div>
</template>

<style scoped>
.path-picker-enter-active,
.path-picker-leave-active {
  transition: opacity 0.16s ease, transform 0.18s cubic-bezier(0.32, 0.72, 0, 1);
}
.path-picker-enter-from,
.path-picker-leave-to {
  opacity: 0;
  transform: translateY(-6px) scale(0.98);
}

.path-list-enter-active,
.path-list-leave-active {
  transition: opacity 0.12s ease, transform 0.12s ease;
}
.path-list-enter-from {
  opacity: 0;
  transform: translateY(4px);
}
.path-list-leave-to {
  opacity: 0;
  transform: translateY(-2px);
}

@media (prefers-reduced-motion: reduce) {
  .path-picker-enter-active,
  .path-picker-leave-active,
  .path-list-enter-active,
  .path-list-leave-active {
    transition-duration: 0.01ms !important;
  }
  .path-picker-enter-from,
  .path-picker-leave-to,
  .path-list-enter-from,
  .path-list-leave-to {
    transform: none !important;
  }
}
</style>
