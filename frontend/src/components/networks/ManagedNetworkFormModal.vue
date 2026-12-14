<script setup>
import BaseModal from '../BaseModal.vue';
import KeyValueLinesEditor from '../KeyValueLinesEditor.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import ToggleOption from '../ui/ToggleOption.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

const props = defineProps({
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

const capabilityOptions = [
  { key: 'internal', label: '内部网络', description: '禁止出网，仅同网互访' },
  { key: 'attachable', label: '允许附加', description: '创建后可手动接入容器' },
  { key: 'enableIpv6', label: '启用 IPv6', description: '为网络分配 IPv6' },
];

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}

function capabilityEnabled(key) {
  if (key === 'internal') return props.internal;
  if (key === 'attachable') return props.attachable;
  return props.enableIpv6;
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
      <SectionCard title="基础配置" description="创建后可被容器创建表单的「网络」选项选用。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label class="field-label">网络名称</label>
            <input :value="name" type="text" :disabled="saving" :class="fieldClass" placeholder="lab-net" @input="updateField('name', $event)" />
          </div>
          <div>
            <label class="field-label">
              驱动
              <InfoTooltip text="通常使用 bridge；其他驱动需宿主机已安装对应插件" />
            </label>
            <input :value="driver" type="text" :disabled="saving" :class="fieldClass" placeholder="bridge" @input="updateField('driver', $event)" />
          </div>
          <div>
            <label class="field-label">
              子网
              <InfoTooltip text="CIDR 网段，如 172.28.0.0/16；也可填网关形式（如 172.33.0.1/24），系统会整理成标准网段" />
            </label>
            <input :value="subnet" type="text" :disabled="saving" :class="fieldClass" placeholder="172.28.0.0/16" @input="updateField('subnet', $event)" />
          </div>
          <div>
            <label class="field-label">
              网关
              <InfoTooltip text="须落在子网内；留空时由 Docker 自动分配" />
            </label>
            <input :value="gateway" type="text" :disabled="saving" :class="fieldClass" placeholder="172.28.0.1" @input="updateField('gateway', $event)" />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="关联与能力" description="仍有容器占用时不可修改或删除。">
        <label class="field-label">
          归属 ID
          <InfoTooltip text="可选标记，用于关联 Compose 项目或单容器来源" />
        </label>
        <input
          :value="composeProjectId"
          type="text"
          :disabled="saving"
          :class="fieldClass"
          placeholder="可选"
          @input="updateField('composeProjectId', $event)"
        />

        <div class="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
          <ToggleOption
            v-for="option in capabilityOptions"
            :key="option.key"
            layout="card"
            :label="option.label"
            :description="option.description"
            :model-value="capabilityEnabled(option.key)"
            :disabled="saving"
            @update:modelValue="emit(`update:${option.key}`, $event)"
          />
        </div>
      </SectionCard>

      <SectionCard>
        <KeyValueLinesEditor
          :model-value="labelsText"
          :rows="3"
          placeholder="例如&#10;env=test&#10;owner=lab"
          helper-text="每行一个 key=value；moegate.managed 与 compose_project_id 会自动补齐"
          @update:modelValue="emit('update:labelsText', $event)"
          @validate="emit('validate-labels')"
        >
          <template #header>
            <p class="text-xs font-semibold tracking-tight text-slate-900">附加标签</p>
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
