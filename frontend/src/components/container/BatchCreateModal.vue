<script setup>
import { computed, reactive, ref, watch } from 'vue';
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';
import { createContainer } from '../../stores/containersStore';

const props = defineProps({
  visible: { type: Boolean, default: false },
  defaultMaxTime: { type: Number, default: 3600 },
});

const emit = defineEmits(['close', 'created']);

const MAX_BATCH = 20;

const form = reactive({
  image: '',
  count: 3,
  maxTime: 3600,
});

const running = ref(false);
const cancelRequested = ref(false);
const progress = ref({ done: 0, total: 0 });
const results = ref([]);
const errorText = ref('');

const succeeded = computed(() => results.value.filter((item) => item.ok).length);
const failed = computed(() => results.value.filter((item) => !item.ok));

watch(
  () => props.visible,
  (visible) => {
    if (!visible) return;
    resetState();
  },
);

function resetState() {
  running.value = false;
  cancelRequested.value = false;
  progress.value = { done: 0, total: 0 };
  results.value = [];
  errorText.value = '';
  form.count = 3;
  form.maxTime = Number(props.defaultMaxTime) || 3600;
}

function validate() {
  if (!form.image.trim()) return '镜像不能为空，例如 nginx:alpine';
  if (!/^[A-Za-z0-9][A-Za-z0-9_.\-/:@]*$/.test(form.image.trim())) return '镜像名包含不支持的字符';
  const count = Number(form.count);
  if (!Number.isInteger(count) || count < 1 || count > MAX_BATCH) return `数量需为 1-${MAX_BATCH} 的整数`;
  const maxTime = Number(form.maxTime);
  if (!Number.isInteger(maxTime) || maxTime <= 0) return '运行时长需为正整数（秒）';
  return '';
}

async function submit() {
  if (running.value) return;
  const message = validate();
  if (message) {
    errorText.value = message;
    return;
  }

  errorText.value = '';
  running.value = true;
  cancelRequested.value = false;
  results.value = [];
  const total = Number(form.count);
  progress.value = { done: 0, total };

  for (let index = 1; index <= total; index += 1) {
    if (cancelRequested.value) break;
    try {
      const result = await createContainer({
        source: 'image',
        image: form.image.trim(),
        max_time: Number(form.maxTime),
      });
      results.value.push({
        index,
        ok: true,
        containerId: result?.data?.container_id || '',
        name: result?.data?.container_name || '',
      });
    } catch (error) {
      results.value.push({ index, ok: false, error: error?.message || '创建失败' });
      // 配额/端口这类系统性失败会连续命中，继续跑只会刷屏
      if (results.value.length >= 2 && results.value.slice(-2).every((item) => !item.ok)) {
        errorText.value = '连续两次失败，已停止剩余任务';
        break;
      }
    } finally {
      progress.value.done = results.value.length;
    }
  }

  running.value = false;
  emit('created', { succeeded: succeeded.value, failed: failed.value.length });
}

function close() {
  if (running.value) {
    cancelRequested.value = true;
    return;
  }
  emit('close');
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="批量创建容器"
    subtitle="同一镜像按顺序创建多台，失败不回滚已成功的实例。"
    icon="bolt"
    width="max-w-[760px]"
    :close-text="running ? '停止' : '关闭'"
    @close="close"
  >
    <div class="space-y-4">
      <SectionCard
        title="创建参数"
        :description="`每个实例独立分配端口与 UUID；单次最多 ${MAX_BATCH} 台，且受平台配额限制。`"
      >
        <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
          <div class="md:col-span-1">
            <label for="batchImage" class="field-label">
              镜像
              <InfoTooltip text="仅支持镜像模式；本地不存在时先拉取；单台失败不中断整批" />
            </label>
            <input
              id="batchImage"
              v-model="form.image"
              type="text"
              placeholder="nginx:alpine"
              :disabled="running"
              :class="fieldClass"
            />
          </div>
          <div>
            <label for="batchCount" class="field-label">
              数量
              <InfoTooltip :text="`单次最多 ${MAX_BATCH} 台，且受平台最大容器数限制`" />
            </label>
            <input
              id="batchCount"
              v-model.number="form.count"
              type="number"
              min="1"
              :max="MAX_BATCH"
              :disabled="running"
              :class="fieldClass"
            />
          </div>
          <div>
            <label for="batchMaxTime" class="field-label">
              运行时长（秒）
              <InfoTooltip text="每台实例独立计时，到期后自动销毁" />
            </label>
            <input
              id="batchMaxTime"
              v-model.number="form.maxTime"
              type="number"
              min="1"
              :disabled="running"
              :class="fieldClass"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard v-if="running || results.length" title="执行进度">
        <div class="flex items-center justify-between text-xs text-slate-600">
          <span>{{ progress.done }} / {{ progress.total }}</span>
          <span>成功 {{ succeeded }} · 失败 {{ failed.length }}</span>
        </div>
        <div class="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
          <div
            class="h-full rounded-full bg-slate-900 transition-all"
            :style="{ width: `${progress.total ? Math.round((progress.done / progress.total) * 100) : 0}%` }"
          ></div>
        </div>

        <ul v-if="results.length" class="mt-3 max-h-[200px] space-y-1.5 overflow-y-auto text-[12px]">
          <li
            v-for="item in results"
            :key="item.index"
            class="flex items-start justify-between gap-3 rounded-lg border px-2.5 py-1.5"
            :class="item.ok ? 'border-emerald-200 bg-emerald-50 text-emerald-800' : 'border-rose-200 bg-rose-50 text-rose-700'"
          >
            <span class="font-medium">#{{ item.index }}</span>
            <span class="min-w-0 flex-1 break-words text-right">
              {{ item.ok ? (item.name || item.containerId || '已创建') : item.error }}
            </span>
          </li>
        </ul>
      </SectionCard>

      <p v-if="errorText" class="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-5 text-amber-800">{{ errorText }}</p>
    </div>

    <template #footer>
      <ModalFooterActions
        :cancel-text="running ? '停止剩余' : '关闭'"
        :submit-text="`创建 ${Number(form.count) || 0} 台`"
        submitting-text="创建中..."
        :disabled="running"
        :submitting="false"
        @cancel="close"
        @submit="submit"
      />
    </template>
  </BaseModal>
</template>
