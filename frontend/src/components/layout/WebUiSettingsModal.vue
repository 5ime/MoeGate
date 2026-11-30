<script setup>
import { ref, watch } from 'vue';
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';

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
const fieldClass =
  'mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55';
const secretFieldClass =
  'w-full rounded-xl border border-slate-200 bg-white py-2 pl-3 pr-11 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55';

watch(
  () => props.visible,
  (open) => {
    if (!open) {
      currentApiKeyVisible.value = false;
      newApiKeyVisible.value = false;
    }
  },
);

function generateApiKey() {
  newApiKeyVisible.value = true;
  emit('generate-api-key');
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="WebUI 与会话"
    subtitle="访问地址、刷新间隔与 API Key 轮换"
    icon="bolt"
    width="max-w-[720px]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard title="连接与刷新" description="前后端分离时填写 API Base；留空使用当前站点。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label for="apiBaseInput" class="block text-xs font-medium text-slate-600">API Base</label>
            <input
              id="apiBaseInput"
              :value="apiBase"
              type="text"
              placeholder="http://127.0.0.1:8080"
              :disabled="changePasswordPending"
              :class="fieldClass"
              @input="emit('update:apiBase', $event.target.value)"
            />
          </div>
          <div>
            <label for="pollIntervalInput" class="block text-xs font-medium text-slate-600">刷新间隔（秒）</label>
            <input
              id="pollIntervalInput"
              :value="pollSec"
              type="number"
              min="1"
              placeholder="留空恢复默认值。"
              :disabled="changePasswordPending"
              :class="fieldClass"
              @input="emit('update:pollSec', $event.target.value)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="修改 API Key" description="可选。保存时二次确认；轮换后全部会话立即失效。">
        <template #header>
          <button
            type="button"
            class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] disabled:opacity-55"
            :disabled="changePasswordPending"
            @click="generateApiKey"
          >随机生成</button>
        </template>

        <label class="block text-xs font-medium text-slate-600">当前 API Key</label>
        <div class="relative mt-2">
          <input
            :value="currentApiKey"
            :type="currentApiKeyVisible ? 'text' : 'password'"
            autocomplete="current-password"
            :disabled="changePasswordPending"
            :class="secretFieldClass"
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
            :class="secretFieldClass"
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
      </SectionCard>
    </div>

    <template #footer>
      <ModalFooterActions
        cancel-text="取消"
        submit-text="保存设置"
        submitting-text="保存中..."
        :disabled="changePasswordPending"
        :submitting="changePasswordPending"
        @cancel="emit('close')"
        @submit="emit('save')"
      />
    </template>
  </BaseModal>
</template>
