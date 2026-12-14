<script setup>
import { computed, ref, watch } from 'vue';
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import ToggleOption from '../ui/ToggleOption.vue';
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

const webhookStatus = computed(() => {
  if (pendingClear.value) {
    return { label: '将关闭', tone: 'danger', detail: '保存后停止推送' };
  }
  if (props.webhookUrlSet) {
    return {
      label: '已配置',
      tone: 'ok',
      detail: props.webhookUrlMasked || '已配置',
    };
  }
  return { label: '未配置', tone: 'muted', detail: '' };
});

const webhookUrlPlaceholder = computed(() => {
  if (props.webhookUrlSet && !pendingClear.value) return '留空则保持现有地址';
  return 'https://example.com/webhook';
});

const webhookHint = computed(() => {
  if (pendingClear.value) {
    return '接收 POST JSON 的 HTTP(S) 端点。保存后将关闭推送；重填 URL 可恢复';
  }
  if (props.webhookUrlSet) {
    return '接收 POST JSON 的 HTTP(S) 端点。留空则保持现有地址';
  }
  return '接收 POST JSON 的 HTTP(S) 端点。填写并保存后启用';
});

const enabledSet = computed(() => new Set(props.enabledCategories || []));
const enabledCategoryCount = computed(() => (props.enabledCategories || []).length);

function onWebhookUrlInput(event) {
  pendingClear.value = false;
  emit('webhook-url-touched', true);
  emit('update:webhookUrl', event.target.value);
}

function clearWebhook() {
  pendingClear.value = true;
  emit('webhook-url-touched', true);
  emit('update:webhookUrl', '');
}

function undoClearWebhook() {
  pendingClear.value = false;
  emit('webhook-url-touched', false);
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
      <SectionCard title="告警 Webhook" description="向 HTTP(S) 端点推送资源告警与容器异常；支持飞书机器人与通用 JSON。">
        <template #header>
          <span
            class="rounded-full border px-2 py-0.5 text-[11px] font-medium"
            :class="{
              'border-emerald-200 bg-emerald-50 text-emerald-700': webhookStatus.tone === 'ok',
              'border-rose-200 bg-rose-50 text-rose-700': webhookStatus.tone === 'danger',
              'border-slate-200 bg-white text-slate-600': webhookStatus.tone === 'muted',
            }"
          >{{ webhookStatus.label }}</span>
        </template>

        <div
          v-if="webhookStatus.detail"
          class="mb-3 flex items-center justify-between gap-3 rounded-xl border px-3.5 py-2.5"
          :class="pendingClear
            ? 'border-rose-200 bg-rose-50/70'
            : 'border-slate-200 bg-slate-50/70'"
        >
          <div class="min-w-0">
            <p class="text-[11px] font-medium text-slate-500">
              {{ pendingClear ? '待清除' : '当前地址' }}
            </p>
            <p
              class="mt-0.5 truncate font-mono text-[11px] leading-4"
              :class="pendingClear ? 'text-rose-700' : 'text-slate-700'"
            >{{ webhookStatus.detail }}</p>
          </div>
          <button
            v-if="webhookUrlSet && !pendingClear"
            type="button"
            class="shrink-0 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 disabled:opacity-55"
            :disabled="saving"
            @click="clearWebhook"
          >清除</button>
          <button
            v-else-if="pendingClear"
            type="button"
            class="shrink-0 rounded-lg border border-rose-200 bg-white px-2.5 py-1 text-[11px] font-medium text-rose-700 transition hover:bg-rose-50 disabled:opacity-55"
            :disabled="saving"
            @click="undoClearWebhook"
          >撤销</button>
        </div>

        <div class="grid grid-cols-1 gap-3 sm:grid-cols-[minmax(0,1fr)_7.5rem]">
          <div class="min-w-0">
            <label for="systemWebhookUrlInput" class="field-label">
              Webhook URL
              <InfoTooltip :text="webhookHint" />
            </label>
            <input
              id="systemWebhookUrlInput"
              :value="webhookUrl"
              type="url"
              :disabled="saving"
              :class="fieldClass"
              :placeholder="webhookUrlPlaceholder"
              @input="onWebhookUrlInput"
            />
          </div>
          <div>
            <label for="systemWebhookTimeoutInput" class="field-label">
              超时
              <InfoTooltip text="推送请求的最长等待时间（秒）" />
            </label>
            <div class="relative mt-2">
              <input
                id="systemWebhookTimeoutInput"
                :value="webhookTimeout"
                type="number"
                min="1"
                step="1"
                :disabled="saving"
                class="field-input w-full pr-9"
                @input="emit('update:webhookTimeout', $event.target.value)"
              />
              <span class="pointer-events-none absolute inset-y-0 right-3 flex items-center text-[11px] text-slate-400">秒</span>
            </div>
          </div>
        </div>

        <div class="mt-3 flex justify-end">
          <button
            type="button"
            class="inline-flex items-center justify-center rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
            :disabled="saving || testSending || !webhookUrlSet || pendingClear"
            title="向已保存的 Webhook 发送测试消息"
            @click="emit('send-test')"
          >{{ testSending ? '发送中...' : '发送测试' }}</button>
        </div>

        <div class="mt-4 border-t border-slate-100 pt-4">
          <div class="mb-2 flex items-center justify-between gap-2">
            <p class="field-label !min-h-0">
              推送类别
              <InfoTooltip text="仅推送已启用的类别；测试消息不受此限制" />
            </p>
            <span class="text-[11px] text-slate-500">已选 {{ enabledCategoryCount }} / {{ availableCategories.length }}</span>
          </div>
          <div class="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <ToggleOption
              v-for="item in availableCategories"
              :key="item.id"
              layout="card"
              :label="item.label"
              :description="item.description"
              :model-value="enabledSet.has(item.id)"
              :disabled="saving"
              @update:modelValue="toggleCategory(item.id, $event)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard
        title="API 调用方白名单"
        description="仅限制 X-API-Key 调用；WebUI 会话不受影响。留空不限制。"
      >
        <label for="systemAllowedIpsInput" class="field-label">
          允许的 IP / CIDR
          <InfoTooltip text="每行一个 IP。用 API Key 保存时须含当前出口 IP；经 WebUI 保存不必。反代请先配可信来源" />
        </label>
        <textarea
          id="systemAllowedIpsInput"
          :value="allowedIpsText"
          rows="4"
          :disabled="saving"
          :class="[fieldClass, 'font-mono']"
          placeholder="每行一个，例如：&#10;127.0.0.1&#10;10.0.0.0/8"
          @input="emit('update:allowedIpsText', $event.target.value)"
        />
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
