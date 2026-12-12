<script setup>
import { computed, ref, watch } from 'vue';
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

const props = defineProps({
  visible: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  testSending: { type: Boolean, default: false },
  webhookUrl: { type: String, default: '' },
  webhookUrlSet: { type: Boolean, default: false },
  webhookUrlMasked: { type: String, default: '' },
  webhookTimeout: { type: String, default: '5' },
  enabledCategories: { type: Array, default: () => [] },
  availableCategories: { type: Array, default: () => [] },
  allowedIpsText: { type: String, default: '' },
});

const emit = defineEmits([
  'close',
  'save',
  'send-test',
  'webhook-url-touched',
  'update:webhookUrl',
  'update:webhookTimeout',
  'update:enabledCategories',
  'update:allowedIpsText',
]);

const pendingClear = ref(false);
watch(
  () => props.visible,
  (visible) => {
    if (visible) pendingClear.value = false;
  },
);

const currentUrl = computed(() => {
  if (pendingClear.value) return '保存后将关闭推送';
  if (props.webhookUrlSet) return props.webhookUrlMasked || '已配置';
  return '';
});

const enabledSet = computed(() => new Set(props.enabledCategories || []));

function onWebhookUrlInput(event) {
  pendingClear.value = false;
  emit('webhook-url-touched');
  emit('update:webhookUrl', event.target.value);
}

function clearWebhook() {
  pendingClear.value = true;
  emit('webhook-url-touched');
  emit('update:webhookUrl', '');
}

function toggleCategory(categoryId, checked) {
  const id = String(categoryId || '').trim();
  if (!id) return;
  const next = new Set(props.enabledCategories || []);
  if (checked) next.add(id);
  else next.delete(id);
  const order = (props.availableCategories || []).map((item) => String(item?.id || '').trim()).filter(Boolean);
  emit('update:enabledCategories', order.length ? order.filter((cid) => next.has(cid)) : [...next]);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="告警与访问控制"
    subtitle="告警推送与 API 调用方白名单"
    icon="bolt"
    width="max-w-[760px]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard
        title="API 调用方白名单"
        description="仅限制 X-API-Key 调用；WebUI 会话不受影响。留空不限制。"
      >
        <label for="systemAllowedIpsInput" class="field-label">允许的 IP / CIDR</label>
        <textarea
          id="systemAllowedIpsInput"
          :value="allowedIpsText"
          rows="4"
          :disabled="saving"
          :class="[fieldClass, 'font-mono']"
          placeholder="每行一个，例如：&#10;127.0.0.1&#10;10.0.0.0/8"
          @input="emit('update:allowedIpsText', $event.target.value)"
        />
        <p class="mt-1.5 text-[11px] leading-4 text-slate-500">
          API Key 保存须含当前出口 IP；经 WebUI 保存不必。反代请先配可信来源。
        </p>
      </SectionCard>

      <SectionCard title="Webhook" description="用于资源告警与容器异常通知。">
        <div
          v-if="currentUrl"
          class="mb-3 flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5"
        >
          <p
            class="min-w-0 truncate font-mono text-[11px] leading-4"
            :class="pendingClear ? 'text-rose-700' : 'text-slate-600'"
          >{{ currentUrl }}</p>
          <button
            v-if="webhookUrlSet && !pendingClear"
            type="button"
            class="shrink-0 text-[11px] font-medium text-slate-600 underline-offset-2 transition hover:text-slate-900 hover:underline disabled:opacity-55"
            :disabled="saving"
            @click="clearWebhook"
          >清除</button>
        </div>

        <label for="systemWebhookUrlInput" class="field-label">
          {{ webhookUrlSet && !pendingClear ? '更换 URL' : 'Webhook URL' }}
        </label>
        <input
          id="systemWebhookUrlInput"
          :value="webhookUrl"
          type="url"
          :disabled="saving"
          :class="fieldClass"
          placeholder="https://example.com/webhook"
          @input="onWebhookUrlInput"
        />

        <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label for="systemWebhookTimeoutInput" class="field-label">超时（秒）</label>
            <input
              id="systemWebhookTimeoutInput"
              :value="webhookTimeout"
              type="number"
              min="1"
              step="1"
              :disabled="saving"
              :class="fieldClass"
              @input="emit('update:webhookTimeout', $event.target.value)"
            />
          </div>
          <div>
            <span class="field-label">连通性</span>
            <button
              type="button"
              class="mt-2 inline-flex w-full items-center justify-center rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
              :disabled="saving || testSending || !webhookUrlSet"
              @click="emit('send-test')"
            >{{ testSending ? '发送中...' : '发送测试' }}</button>
          </div>
        </div>

        <div class="mt-4">
          <p class="field-label">推送类别</p>
          <div class="mt-2 space-y-2">
            <label
              v-for="item in availableCategories"
              :key="item.id"
              class="flex items-start gap-3 rounded-xl border border-slate-200 bg-slate-50/70 px-3.5 py-2.5 transition"
              :class="saving ? 'cursor-not-allowed opacity-55' : 'cursor-pointer hover:border-slate-300'"
            >
              <input
                type="checkbox"
                class="mt-0.5 h-3.5 w-3.5 rounded border-slate-300"
                :checked="enabledSet.has(item.id)"
                :disabled="saving"
                @change="toggleCategory(item.id, $event.target.checked)"
              />
              <span class="min-w-0">
                <span class="block text-sm font-medium text-slate-900">{{ item.label }}</span>
                <span class="mt-0.5 block text-[11px] leading-4 text-slate-500">{{ item.description }}</span>
              </span>
            </label>
          </div>
        </div>

        <p class="mt-1.5 text-[11px] leading-4 text-slate-500">
          <template v-if="pendingClear">保存后关闭；也可重新填写 URL。</template>
          <template v-else-if="webhookUrlSet">不填则保持现有地址。取消勾选的类别不会推送。</template>
          <template v-else>填写并保存后启用；测试消息不受类别限制。</template>
        </p>
      </SectionCard>
    </div>

    <template #footer>
      <ModalFooterActions
        cancel-text="取消"
        submit-text="保存设置"
        submitting-text="保存中..."
        :disabled="saving"
        :submitting="saving"
        @cancel="emit('close')"
        @submit="emit('save')"
      />
    </template>
  </BaseModal>
</template>
