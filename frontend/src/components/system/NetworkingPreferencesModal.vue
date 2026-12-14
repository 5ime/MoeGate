<script setup>
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

defineProps({
  visible: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  composeManagedSubnetPool: { type: String, default: '172.30.0.0/16' },
  composeManagedSubnetPrefix: { type: String, default: '24' },
});

const emit = defineEmits([
  'close',
  'save',
  'update:composeManagedSubnetPool',
  'update:composeManagedSubnetPrefix',
]);

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="Compose 网络池"
    subtitle="仅影响新建 Compose 项目的子网分配"
    icon="bolt"
    width="max-w-[760px]"
    @close="emit('close')"
  >
    <SectionCard title="地址分配" description="Compose 项目从该池划分子网；单容器手填 network 不受影响。">
      <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div>
          <label for="composeSubnetPoolInput" class="field-label">
            地址池
            <InfoTooltip text="Compose 项目从此 CIDR 池划分子网，例如 172.30.0.0/16" />
          </label>
          <input
            id="composeSubnetPoolInput"
            :value="composeManagedSubnetPool"
            type="text"
            :disabled="saving"
            :class="fieldClass"
            placeholder="例如：172.30.0.0/16"
            @input="updateField('composeManagedSubnetPool', $event)"
          />
        </div>
        <div>
          <label for="composeSubnetPrefixInput" class="field-label">
            项目子网前缀
            <InfoTooltip text="如 24 表示每个项目分配 /24；数值越大，子网越小" />
          </label>
          <input
            id="composeSubnetPrefixInput"
            :value="composeManagedSubnetPrefix"
            type="number"
            min="1"
            max="30"
            :disabled="saving"
            :class="fieldClass"
            @input="updateField('composeManagedSubnetPrefix', $event)"
          />
        </div>
      </div>
    </SectionCard>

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
