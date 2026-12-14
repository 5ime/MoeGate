<script setup>
import BaseModal from '../BaseModal.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

const props = defineProps({
  visible: { type: Boolean, default: false },
  pending: { type: Boolean, default: false },
  type: { type: String, default: 'tcp' },
  localPort: { type: String, default: '' },
  remotePort: { type: String, default: '' },
  domain: { type: String, default: '' },
});

const emit = defineEmits([
  'close',
  'save',
  'update:type',
  'update:localPort',
  'update:remotePort',
  'update:domain',
]);

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="编辑代理"
    icon="bolt"
    width="max-w-[720px]"
    close-text="取消"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <div class="rounded-2xl border border-slate-200 bg-white p-4">
        <p class="mb-3 text-xs font-semibold tracking-tight text-slate-900">端口与类型</p>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label for="editFrpType" class="field-label">
              类型
              <InfoTooltip text="tcp/udp 走端口转发；http/https 可配合域名做虚拟主机" />
            </label>
            <input
              id="editFrpType"
              :value="type"
              type="text"
              :disabled="pending"
              placeholder="tcp / http / https / udp"
              :class="fieldClass"
              @input="updateField('type', $event)"
            />
          </div>
          <div>
            <label for="editFrpLocalPort" class="field-label">
              本地端口
              <InfoTooltip text="本机（或容器映射后）对外提供服务的端口" />
            </label>
            <input
              id="editFrpLocalPort"
              :value="localPort"
              type="number"
              min="1"
              :disabled="pending"
              placeholder="如: 8080"
              :class="fieldClass"
              @input="updateField('localPort', $event)"
            />
          </div>
          <div>
            <label for="editFrpRemotePort" class="field-label">
              远程端口
              <InfoTooltip text="frps 对外暴露的端口" />
            </label>
            <input
              id="editFrpRemotePort"
              :value="remotePort"
              type="number"
              min="1024"
              max="65535"
              :disabled="pending"
              placeholder="如: 20080"
              :class="fieldClass"
              @input="updateField('remotePort', $event)"
            />
          </div>
        </div>
      </div>

      <div v-show="['http','https'].includes(String(type || '').toLowerCase())" class="rounded-2xl border border-slate-200 bg-white p-4">
        <p class="mb-3 text-xs font-semibold tracking-tight text-slate-900">域名</p>
        <label for="editFrpDomain" class="field-label">
          域名
          <InfoTooltip text="自定义访问域名，需与 frps 域名后缀/证书配置匹配" />
        </label>
        <input
          id="editFrpDomain"
          :value="domain"
          type="text"
          :disabled="pending"
          placeholder="如: xxx.example.com"
          :class="fieldClass"
          @input="updateField('domain', $event)"
        />
      </div>
    </div>

    <template #footer>
      <ModalFooterActions
        cancel-text="取消"
        submit-text="保存修改"
        submitting-text="保存中..."
        :disabled="false"
        :submitting="pending"
        @cancel="emit('close')"
        @submit="emit('save')"
      />
    </template>
  </BaseModal>
</template>

