<script setup>
import BaseModal from '../BaseModal.vue';
import KeyValueLinesEditor from '../KeyValueLinesEditor.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';

defineProps({
  visible: { type: Boolean, default: false },
  title: { type: String, default: '创建受管网络' },
  subtitle: { type: String, default: '' },
  saving: { type: Boolean, default: false },
  name: { type: String, default: '' },
  driver: { type: String, default: 'bridge' },
  subnet: { type: String, default: '' },
  gateway: { type: String, default: '' },
  composeProjectId: { type: String, default: '' },
  internal: { type: Boolean, default: false },
  attachable: { type: Boolean, default: false },
  enableIpv6: { type: Boolean, default: false },
  labelsText: { type: String, default: '' },
});

const emit = defineEmits([
  'close',
  'save',
  'validate-labels',
  'update:name',
  'update:driver',
  'update:subnet',
  'update:gateway',
  'update:composeProjectId',
  'update:internal',
  'update:attachable',
  'update:enableIpv6',
  'update:labelsText',
]);

const fieldClass =
  'mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55';

const capabilityOptions = [
  { key: 'internal', label: '内部网络', description: '仅网络内互通' },
  { key: 'attachable', label: '允许附加', description: '允许后续手动连接' },
  { key: 'enableIpv6', label: '启用 IPv6', description: '开启 IPv6' },
];

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}

function updateBool(field, event) {
  emit(`update:${field}`, !!event.target.checked);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    :title="title"
    :subtitle="subtitle"
    icon="bolt"
    width="max-w-[920px]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard title="基础配置" description="子网可填 172.33.0.1/24，系统会整理成标准网段；网关须在子网内。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label class="block text-xs font-medium text-slate-600">网络名称</label>
            <input :value="name" type="text" :disabled="saving" :class="fieldClass" placeholder="lab-net" @input="updateField('name', $event)" />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600">驱动</label>
            <input :value="driver" type="text" :disabled="saving" :class="fieldClass" placeholder="bridge" @input="updateField('driver', $event)" />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600">子网</label>
            <input :value="subnet" type="text" :disabled="saving" :class="fieldClass" placeholder="172.28.0.0/16" @input="updateField('subnet', $event)" />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600">网关</label>
            <input :value="gateway" type="text" :disabled="saving" :class="fieldClass" placeholder="172.28.0.1" @input="updateField('gateway', $event)" />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="关联与能力" description="归属 ID 可选，用于标记 Compose 项目或单容器来源。">
        <label class="block text-xs font-medium text-slate-600">归属 ID</label>
        <input
          :value="composeProjectId"
          type="text"
          :disabled="saving"
          :class="fieldClass"
          placeholder="可选"
          @input="updateField('composeProjectId', $event)"
        />

        <div class="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <label
            v-for="option in capabilityOptions"
            :key="option.key"
            class="flex items-start gap-2.5 rounded-xl border border-slate-200 bg-slate-50/70 px-3 py-2.5 text-sm text-slate-700"
          >
            <input
              :checked="option.key === 'internal' ? internal : option.key === 'attachable' ? attachable : enableIpv6"
              type="checkbox"
              class="mt-0.5 h-4 w-4 rounded border-slate-300 text-slate-900 focus:ring-slate-400"
              :disabled="saving"
              @change="updateBool(option.key, $event)"
            />
            <span>
              <span class="block text-xs font-medium text-slate-800">{{ option.label }}</span>
              <span class="mt-0.5 block text-[11px] leading-4 text-slate-500">{{ option.description }}</span>
            </span>
          </label>
        </div>
        <p class="mt-1.5 text-[11px] leading-4 text-slate-500">网络仍被容器占用时，无法修改或删除。</p>
      </SectionCard>

      <SectionCard>
        <KeyValueLinesEditor
          :model-value="labelsText"
          :rows="3"
          placeholder="例如&#10;env=test&#10;owner=lab"
          helper-text="moegate.managed 与 compose_project_id 会自动补齐。"
          @update:modelValue="emit('update:labelsText', $event)"
          @validate="emit('validate-labels')"
        >
          <template #header>
            <div>
              <p class="text-xs font-semibold tracking-tight text-slate-900">附加标签</p>
              <p class="mt-1 text-xs text-slate-500">每行一个 key=value。</p>
            </div>
          </template>
        </KeyValueLinesEditor>
      </SectionCard>
    </div>

    <template #footer>
      <ModalFooterActions
        cancel-text="取消"
        submit-text="保存网络"
        submitting-text="保存中..."
        :disabled="saving"
        :submitting="saving"
        @cancel="emit('close')"
        @submit="emit('save')"
      />
    </template>
  </BaseModal>
</template>
