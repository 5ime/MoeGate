<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { listBuildPaths } from '../../api/client';
import { useUiStore } from '../../stores/uiStore';

const props = defineProps({
  form: { type: Object, required: true },
});

const uiStore = useUiStore();
const dirsLoading = ref(false);
const dirsFailed = ref(false);
const dirListing = ref(null);
const dropdownOpen = ref(false);
const highlightIndex = ref(-1);
const comboRoot = ref(null);
let searchTimer = 0;

const directories = computed(() => dirListing.value?.directories || []);
const isSearching = computed(() => Boolean(String(dirListing.value?.query || '').trim()));

async function loadDirectories(path = '', q = '') {
  dirsLoading.value = true;
  dirsFailed.value = false;
  try {
    dirListing.value = (await listBuildPaths(path, q))?.data || null;
  } catch (error) {
    dirsFailed.value = true;
    dirListing.value = null;
    uiStore.showMessage(error.message || '加载目录失败', 'error');
  } finally {
    dirsLoading.value = false;
  }
}

function selectDirectory(entry) {
  if (!entry?.path) return;
  props.form.path = entry.path;
  dropdownOpen.value = false;
  highlightIndex.value = -1;
}

function openDirectory(entry) {
  props.form.path = '';
  loadDirectories(entry.relative_path || '');
}

function goParent() {
  if (!dirListing.value || dirListing.value.parent_relative_path === null) return;
  loadDirectories(dirListing.value.parent_relative_path || '');
}

function openDropdown() {
  dropdownOpen.value = true;
  const keyword = String(props.form.path || '').trim();
  if (keyword && !keyword.includes('\\') && !keyword.includes('/')) {
    loadDirectories('', keyword);
    return;
  }
  if (!dirListing.value && !dirsLoading.value) loadDirectories('');
}

function scheduleSearch() {
  dropdownOpen.value = true;
  window.clearTimeout(searchTimer);
  searchTimer = window.setTimeout(() => {
    const keyword = String(props.form.path || '').trim();
    if (keyword.includes('\\') || keyword.includes('/')) {
      loadDirectories('');
      return;
    }
    loadDirectories('', keyword);
  }, 180);
}

function onKeydown(event) {
  if (!dropdownOpen.value) {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      openDropdown();
    }
    return;
  }
  if (event.key === 'Escape') {
    dropdownOpen.value = false;
    return;
  }
  if (event.key === 'ArrowDown') {
    event.preventDefault();
    highlightIndex.value = Math.min(highlightIndex.value + 1, directories.value.length - 1);
    return;
  }
  if (event.key === 'ArrowUp') {
    event.preventDefault();
    highlightIndex.value = Math.max(highlightIndex.value - 1, 0);
    return;
  }
  if (event.key === 'Enter' && highlightIndex.value >= 0) {
    event.preventDefault();
    selectDirectory(directories.value[highlightIndex.value]);
  }
}

function onDocumentPointerDown(event) {
  if (!comboRoot.value?.contains(event.target)) dropdownOpen.value = false;
}

watch(
  () => props.form.source,
  (source) => {
    if (source === 'path' && dropdownOpen.value && !dirListing.value && !dirsLoading.value) {
      loadDirectories('');
    }
  },
);

onMounted(() => {
  document.addEventListener('pointerdown', onDocumentPointerDown);
});

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocumentPointerDown);
  window.clearTimeout(searchTimer);
});
</script>

<template>
  <div class="rounded-xl border border-slate-200 p-5 md:p-6">
    <div class="mb-4 flex items-center gap-2 text-sm font-semibold tracking-tight text-slate-900">
      <svg class="h-[18px] w-[18px] flex-shrink-0 text-slate-500" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M3 4.25A2.25 2.25 0 015.25 2h5.532a2.25 2.25 0 011.591.659l4.418 4.418A2.25 2.25 0 0117.25 8.59V17.75A2.25 2.25 0 0115 20H5.25A2.25 2.25 0 013 17.75V4.25z" clip-rule="evenodd"/></svg>
      <span>部署来源</span>
    </div>

    <div class="relative flex gap-0 rounded-xl border border-slate-200 bg-slate-50 p-1">
      <div
        class="pointer-events-none absolute bottom-1 left-1 top-1 w-[calc(50%-4px)] rounded-lg border border-slate-200 bg-white shadow-[0_1px_3px_rgba(0,0,0,0.06)] transition-transform duration-200"
        :style="{ transform: props.form.source === 'image' ? 'translateX(100%)' : 'translateX(0%)' }"
        aria-hidden="true"
      ></div>
      <button type="button" class="relative z-10 flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-transparent py-2 text-sm font-medium text-slate-500 transition hover:text-slate-700" :class="{ 'text-slate-900': props.form.source === 'path' }" @click="props.form.source = 'path'">路径</button>
      <button type="button" class="relative z-10 flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-transparent py-2 text-sm font-medium text-slate-500 transition hover:text-slate-700" :class="{ 'text-slate-900': props.form.source === 'image' }" @click="props.form.source = 'image'">镜像</button>
    </div>

    <div v-if="props.form.source === 'path'" class="mt-3">
      <label for="containerPath" class="mb-2 block text-sm font-medium text-slate-900">Dockerfile / Compose 路径</label>
      <div ref="comboRoot" class="relative">
        <input
          id="containerPath"
          v-model="props.form.path"
          type="text"
          required
          autocomplete="off"
          placeholder="点击搜索或填写路径"
          class="w-full rounded-[12px] border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 transition focus:border-slate-400 focus:outline-none focus:ring-4 focus:ring-slate-100"
          @focus="openDropdown"
          @input="scheduleSearch"
          @keydown="onKeydown"
        />

        <div
          v-if="dropdownOpen"
          class="absolute z-20 mt-1.5 w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-[0_12px_32px_-16px_rgba(15,23,42,0.35)]"
        >
          <div class="flex items-center justify-between gap-2 border-b border-slate-100 px-3 py-2">
            <p class="min-w-0 truncate text-[11px] text-slate-500" :title="dirListing?.path || ''">
              {{ isSearching ? '搜索结果' : (dirListing?.path || '白名单目录') }}
            </p>
            <button
              v-if="!isSearching && dirListing?.relative_path"
              type="button"
              class="shrink-0 rounded-md border border-slate-200 px-2 py-0.5 text-[10px] text-slate-600 hover:bg-slate-50 disabled:opacity-50"
              :disabled="dirsLoading"
              @mousedown.prevent="goParent"
            >上级</button>
          </div>

          <p v-if="dirsLoading" class="px-3 py-3 text-xs text-slate-500">正在搜索目录…</p>
          <p v-else-if="dirsFailed" class="px-3 py-3 text-xs text-slate-500">目录加载失败，请重试。</p>
          <p v-else-if="!directories.length" class="px-3 py-3 text-xs text-slate-500">没有匹配的目录。</p>
          <ul v-else class="max-h-64 overflow-y-auto py-1">
            <li v-for="(entry, index) in directories" :key="entry.path">
              <div
                class="flex items-center gap-2 px-2 py-1.5"
                :class="index === highlightIndex ? 'bg-slate-50' : ''"
              >
                <button
                  type="button"
                  class="min-w-0 flex-1 truncate text-left text-xs font-medium text-slate-800"
                  :title="entry.path"
                  @mousedown.prevent="selectDirectory(entry)"
                >
                  {{ isSearching ? entry.relative_path : entry.name }}
                  <span v-if="entry.deployable" class="ml-1 text-[10px] font-normal text-emerald-600">{{ entry.has_compose ? 'Compose' : 'Dockerfile' }}</span>
                </button>
                <button
                  type="button"
                  class="shrink-0 rounded-md border border-slate-200 px-2 py-0.5 text-[10px] text-slate-600 hover:bg-slate-50"
                  @mousedown.prevent="openDirectory(entry)"
                >打开</button>
              </div>
            </li>
          </ul>
          <p v-if="dirListing?.truncated" class="border-t border-slate-100 px-3 py-2 text-[11px] text-amber-700">结果过多，仅显示部分条目。</p>
        </div>
      </div>
      <p class="mt-1.5 text-xs leading-relaxed text-slate-500">点击输入框搜索白名单目录，也可直接填写完整路径。</p>
    </div>

    <div v-else class="mt-3">
      <label for="containerImage" class="mb-2 block text-sm font-medium text-slate-900">镜像名称</label>
      <input id="containerImage" v-model="props.form.image" type="text" required placeholder="nginx:latest" class="w-full rounded-[12px] border border-slate-200 bg-white px-4 py-3 text-sm text-slate-900 transition focus:border-slate-400 focus:outline-none focus:ring-4 focus:ring-slate-100" />
      <p class="mt-1.5 text-xs leading-relaxed text-slate-500">镜像将直接拉取运行，跳过构建流程</p>
    </div>
  </div>
</template>
