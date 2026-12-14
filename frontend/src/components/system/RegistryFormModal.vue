<script setup>
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

defineProps({
  visible: { type: Boolean, default: false },
  title: { type: String, default: '添加仓库' },
  saving: { type: Boolean, default: false },
  passwordHint: { type: String, default: '' },
  address: { type: String, default: '' },
  name: { type: String, default: '' },
  username: { type: String, default: '' },
  password: { type: String, default: '' },
  namespace: { type: String, default: '' },
  remark: { type: String, default: '' },
});

const emit = defineEmits([
  'close',
  'save',
  'update:address',
  'update:name',
  'update:username',
  'update:password',
  'update:namespace',
  'update:remark',
]);

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    :title="title"
    subtitle="拉取匹配地址的镜像时自动使用该凭证"
    icon="bolt"
    width="max-w-[640px]"
    z-index="z-[9400]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard title="仓库信息" description="地址与命名空间用于匹配镜像并拼前缀。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div class="sm:col-span-2">
            <label for="registryAddressInput" class="field-label">仓库地址</label>
            <input
              id="registryAddressInput"
              :value="address"
              type="text"
              :disabled="saving"
              :class="fieldClass"
              placeholder="ccr.ccs.tencentyun.com"
              @input="updateField('address', $event)"
            />
          </div>
          <div>
            <label for="registryNameInput" class="field-label">仓库名</label>
            <input
              id="registryNameInput"
              :value="name"
              type="text"
              :disabled="saving"
              :class="fieldClass"
              placeholder="可选显示名"
              @input="updateField('name', $event)"
            />
          </div>
          <div>
            <label for="registryNamespaceInput" class="field-label">命名空间</label>
            <input
              id="registryNamespaceInput"
              :value="namespace"
              type="text"
              :disabled="saving"
              :class="fieldClass"
              placeholder="可选"
              @input="updateField('namespace', $event)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="登录凭证" description="仅服务端保存，列表只返回脱敏信息。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label for="registryUsernameInput" class="field-label">用户</label>
            <input
              id="registryUsernameInput"
              :value="username"
              type="text"
              autocomplete="username"
              :disabled="saving"
              :class="fieldClass"
              placeholder="仓库用户"
              @input="updateField('username', $event)"
            />
          </div>
          <div>
            <label for="registryPasswordInput" class="field-label">
              密码
              <InfoTooltip v-if="passwordHint" :text="passwordHint" />
            </label>
            <input
              id="registryPasswordInput"
              :value="password"
              type="password"
              autocomplete="new-password"
              :disabled="saving"
              :class="fieldClass"
              placeholder="仓库密码"
              @input="updateField('password', $event)"
            />
          </div>
          <div class="sm:col-span-2">
            <label for="registryRemarkInput" class="field-label">备注</label>
            <input
              id="registryRemarkInput"
              :value="remark"
              type="text"
              :disabled="saving"
              :class="fieldClass"
              placeholder="可选"
              @input="updateField('remark', $event)"
            />
          </div>
        </div>
      </SectionCard>
    </div>

    <template #footer>
      <ModalFooterActions
        cancel-text="取消"
        submit-text="保存"
        submitting-text="保存中..."
        :disabled="saving"
        :submitting="saving"
        @cancel="emit('close')"
        @submit="emit('save')"
      />
    </template>
  </BaseModal>
</template>
