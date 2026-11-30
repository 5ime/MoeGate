<script setup>
import { ref, watch } from 'vue';
import BaseModal from '../BaseModal.vue';

const props = defineProps({
  visible: { type: Boolean, default: false },
  apiBase: { type: String, default: '' },
  pollSec: { type: String, default: '' },
  currentApiKey: { type: String, default: '' },
  newApiKey: { type: String, default: '' },
  changePasswordPending: { type: Boolean, default: false },
});

const emit = defineEmits([
  'close',
  'save',
  'generate-api-key',
  'update:apiBase',
  'update:pollSec',
  'update:currentApiKey',
  'update:newApiKey',
]);

const currentApiKeyVisible = ref(false);
const newApiKeyVisible = ref(false);

watch(() => props.visible, (open) => {
  if (!open) {
    currentApiKeyVisible.value = false;
    newApiKeyVisible.value = false;
  }
});

function generateApiKey() {
  newApiKeyVisible.value = true;
  emit('generate-api-key');
}
</script>

<template>
  <BaseModal :visible="visible" title="WebUI 与会话" subtitle="访问地址、刷新间隔与 API Key 轮换" icon="bolt" width="max-w-[720px]" close-text="取消" @close="emit('close')">
    <div class="space-y-4">
      <div class="rounded-2xl border border-slate-200 bg-white p-4">
        <div class="mb-3">
          <p class="text-xs font-semibold tracking-tight text-slate-900">API Base</p>
          <p class="mt-1 text-xs text-slate-500">前后端分离部署时填写；留空则使用当前站点。</p>
        </div>
        <label for="apiBaseInput" class="block text-xs font-medium text-slate-600">地址</label>
        <input
          id="apiBaseInput"
          :value="apiBase"
          type="text"
          placeholder="例如：http://127.0.0.1:8080"
          :disabled="changePasswordPending"
          class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55"
          @input="emit('update:apiBase', $event.target.value)"
        />
      </div>

      <div class="rounded-2xl border border-slate-200 bg-white p-4">
        <div class="mb-3">
          <p class="text-xs font-semibold tracking-tight text-slate-900">自动刷新</p>
          <p class="mt-1 text-xs text-slate-500">控制台自动刷新当前标签页的数据。</p>
        </div>
        <label for="pollIntervalInput" class="block text-xs font-medium text-slate-600">刷新间隔（秒）</label>
        <input
          id="pollIntervalInput"
          :value="pollSec"
          type="number"
          min="1"
          placeholder="默认 30"
          :disabled="changePasswordPending"
          class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55"
          @input="emit('update:pollSec', $event.target.value)"
        />
        <p class="mt-2 text-xs text-slate-500">留空将恢复默认值。</p>
      </div>

      <div class="rounded-2xl border border-slate-200 bg-white p-4">
        <div class="mb-3 flex flex-wrap items-start justify-between gap-2">
          <div>
            <p class="text-xs font-semibold tracking-tight text-slate-900">修改 API Key（可选）</p>
            <p class="mt-1 text-xs text-slate-500">填写后点「保存设置」会二次确认；轮换后全部会话立即失效。</p>
          </div>
          <button
            type="button"
            class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] disabled:opacity-55"
            :disabled="changePasswordPending"
            @click="generateApiKey"
          >
            随机生成
          </button>
        </div>

        <label class="block text-xs font-medium text-slate-600">当前 API Key</label>
        <div class="relative mt-2">
          <input
            :value="currentApiKey"
            :type="currentApiKeyVisible ? 'text' : 'password'"
            autocomplete="current-password"
            :disabled="changePasswordPending"
            class="w-full rounded-xl border border-slate-200 bg-white py-2 pl-3 pr-11 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55"
            @input="emit('update:currentApiKey', $event.target.value)"
          />
          <button
            type="button"
            class="absolute inset-y-0 right-0 inline-flex w-11 items-center justify-center text-slate-400 transition hover:text-slate-700"
            :aria-label="currentApiKeyVisible ? '隐藏当前 API Key' : '显示当前 API Key'"
            @click="currentApiKeyVisible = !currentApiKeyVisible"
          >
            <svg v-if="currentApiKeyVisible" class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M3 3l18 18M10.584 10.587A2 2 0 0012 14a2 2 0 001.414-.586m2.122-2.12A6.5 6.5 0 0112 16.5c-3.582 0-6.574-2.24-7.96-5.5a8.96 8.96 0 012.27-3.09M9.88 5.09A8.96 8.96 0 0112 4.5c3.582 0 6.574 2.24 7.96 5.5a8.97 8.97 0 01-1.722 2.49" />
            </svg>
            <svg v-else class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
          </button>
        </div>

        <label class="mt-3 block text-xs font-medium text-slate-600">新 API Key</label>
        <div class="relative mt-2">
          <input
            :value="newApiKey"
            :type="newApiKeyVisible ? 'text' : 'password'"
            autocomplete="new-password"
            :disabled="changePasswordPending"
            class="w-full rounded-xl border border-slate-200 bg-white py-2 pl-3 pr-11 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55"
            @input="emit('update:newApiKey', $event.target.value)"
          />
          <button
            type="button"
            class="absolute inset-y-0 right-0 inline-flex w-11 items-center justify-center text-slate-400 transition hover:text-slate-700"
            :aria-label="newApiKeyVisible ? '隐藏新 API Key' : '显示新 API Key'"
            @click="newApiKeyVisible = !newApiKeyVisible"
          >
            <svg v-if="newApiKeyVisible" class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M3 3l18 18M10.584 10.587A2 2 0 0012 14a2 2 0 001.414-.586m2.122-2.12A6.5 6.5 0 0112 16.5c-3.582 0-6.574-2.24-7.96-5.5a8.96 8.96 0 012.27-3.09M9.88 5.09A8.96 8.96 0 0112 4.5c3.582 0 6.574 2.24 7.96 5.5a8.97 8.97 0 01-1.722 2.49" />
            </svg>
            <svg v-else class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="1.8" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
          </button>
        </div>
      </div>
    </div>

    <template #footer>
      <button class="inline-flex h-9 items-center justify-center gap-1.5 rounded-[10px] border border-slate-200 bg-white px-3.5 text-sm font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55" :disabled="changePasswordPending" @click="emit('close')">取消</button>
      <button id="saveSettingsBtn" class="inline-flex h-9 items-center justify-center gap-1.5 rounded-[10px] border border-slate-900 bg-slate-900 px-3.5 text-sm font-medium text-white transition hover:border-slate-700 hover:bg-slate-700 active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55" :disabled="changePasswordPending" @click="emit('save')">{{ changePasswordPending ? '保存中...' : '保存设置' }}</button>
    </template>
  </BaseModal>
</template>
