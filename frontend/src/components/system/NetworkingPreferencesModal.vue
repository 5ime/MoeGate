<script setup>
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';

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

const fieldClass =
  'mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55';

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
          <label for="composeSubnetPoolInput" class="block text-xs font-medium text-slate-600">地址池</label>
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
          <label for="composeSubnetPrefixInput" class="block text-xs font-medium text-slate-600">项目子网前缀</label>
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
      <p class="mt-1.5 text-[11px] leading-4 text-slate-500">24 表示默认 /24；数值越大，单个项目子网越小。</p>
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
