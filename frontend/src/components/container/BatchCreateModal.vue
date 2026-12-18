<script setup>
import { computed, reactive, ref, watch } from 'vue';
import BaseModal from '../BaseModal.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';
import {
  cancelBatchCreateJob,
  getBatchCreateJob,
  submitBatchCreate,
} from '../../stores/containersStore';

const props = defineProps({
  visible: { type: Boolean, default: false },
  defaultMaxTime: { type: Number, default: 3600 },
});

const emit = defineEmits(['close', 'created']);

const MAX_BATCH = 20;
const form = reactive({ image: '', count: 3, maxTime: 3600 });
const running = ref(false);
const jobId = ref('');
const results = ref([]);
const errorText = ref('');
const statusText = ref('');

const succeeded = computed(() => results.value.filter((item) => item.ok).length);

watch(
  () => props.visible,
  (visible) => {
    if (!visible) return;
    running.value = false;
    jobId.value = '';
    results.value = [];
    errorText.value = '';
    statusText.value = '';
    form.count = 3;
    form.maxTime = Number(props.defaultMaxTime) || 3600;
  },
);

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
  statusText.value = '任务提交中...';
  running.value = true;
  results.value = [];

  try {
    const submitted = await submitBatchCreate({
      source: 'image',
      image: form.image.trim(),
      max_time: Number(form.maxTime),
      count: Number(form.count),
    });
    jobId.value = String(submitted?.data?.job_id || '');
    if (!jobId.value) throw new Error('未返回任务 ID');

    while (running.value) {
      const job = (await getBatchCreateJob(jobId.value))?.data || {};
      results.value = job.results || [];
      statusText.value = `状态: ${job.status}（成功 ${job.succeeded || 0} / 失败 ${job.failed || 0}）`;
      if (['success', 'failed', 'cancelled'].includes(String(job.status || ''))) {
        if (job.error) errorText.value = String(job.error);
        break;
      }
      await new Promise((resolve) => setTimeout(resolve, 800));
    }
  } catch (error) {
    errorText.value = error?.message || '批量创建失败';
  } finally {
    running.value = false;
    emit('created', {
      succeeded: succeeded.value,
      failed: results.value.filter((item) => !item.ok).length,
    });
  }
}

async function close() {
  if (running.value && jobId.value) {
    try {
      await cancelBatchCreateJob(jobId.value);
      statusText.value = '已请求停止，等待当前实例结束...';
    } catch {
      // ignore
    }
    return;
  }
  emit('close');
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="批量创建容器"
    subtitle="后端排队创建；断线后仍可凭任务状态核对结果。单次最多 20 台。"
    icon="bolt"
    width="max-w-[720px]"
    :close-text="running ? '停止' : '关闭'"
    @close="close"
  >
    <div class="space-y-4">
      <div class="grid grid-cols-1 gap-4 md:grid-cols-3">
        <div class="md:col-span-1">
          <label for="batchImage" class="field-label">
            镜像
            <InfoTooltip text="仅镜像模式；连续两次失败会停止剩余任务" />
          </label>
          <input
            id="batchImage"
            v-model="form.image"
            type="text"
            :class="fieldClass"
            :disabled="running"
            placeholder="nginx:alpine"
          />
        </div>
        <div>
          <label for="batchCount" class="field-label">数量</label>
          <input
            id="batchCount"
            v-model.number="form.count"
            type="number"
            min="1"
            :max="MAX_BATCH"
            :class="fieldClass"
            :disabled="running"
          />
        </div>
        <div>
          <label for="batchMaxTime" class="field-label">运行时长（秒）</label>
          <input
            id="batchMaxTime"
            v-model.number="form.maxTime"
            type="number"
            min="1"
            :class="fieldClass"
            :disabled="running"
          />
        </div>
      </div>

      <div v-if="running || results.length" class="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-700">
        <p>{{ statusText }}</p>
        <p v-if="errorText" class="mt-1 text-rose-700">{{ errorText }}</p>
        <ul v-if="results.length" class="mt-2 max-h-40 space-y-1 overflow-auto font-mono text-[11px]">
          <li v-for="item in results" :key="item.index">
            #{{ item.index }}
            <span v-if="item.ok" class="text-emerald-700">ok {{ item.container_name || item.container_id }}</span>
            <span v-else class="text-rose-700">fail {{ item.error }}</span>
          </li>
        </ul>
      </div>
      <p v-else-if="errorText" class="text-sm text-rose-700">{{ errorText }}</p>
    </div>

    <template #footer>
      <ModalFooterActions
        :confirm-text="running ? '创建中...' : '开始创建'"
        :confirm-disabled="running"
        :cancel-text="running ? '停止' : '关闭'"
        @confirm="submit"
        @cancel="close"
      />
    </template>
  </BaseModal>
</template>
