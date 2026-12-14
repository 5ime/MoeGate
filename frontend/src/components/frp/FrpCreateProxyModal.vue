<script setup>
import BaseModal from '../BaseModal.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

const props = defineProps({
  visible: { type: Boolean, default: false },
  pending: { type: Boolean, default: false },
  enabled: { type: Boolean, default: true },
  name: { type: String, default: '' },
  localPort: { type: String, default: '' },
  remotePort: { type: String, default: '' },
  type: { type: String, default: 'tcp' },
  domain: { type: String, default: '' },
});

const emit = defineEmits([
  'close',
  'submit',
  'update:name',
  'update:localPort',
  'update:remotePort',
  'update:type',
  'update:domain',
]);

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="新增代理"
    icon="bolt"
    width="max-w-[640px]"
    close-text="取消"
    @close="emit('close')"
  >
    <form id="createFrpForm" @submit.prevent="emit('submit')">
      <div class="space-y-4">
        <div class="rounded-xl border border-slate-200 bg-white p-4">
          <p class="mb-3 text-xs font-semibold tracking-tight text-slate-900">基础信息</p>

          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label for="frpName" class="field-label">名称 *</label>
              <input
                id="frpName"
                :value="name"
                type="text"
                placeholder="如: web-uid-123"
                required
                :disabled="pending"
                :class="fieldClass"
                @input="updateField('name', $event)"
              />
            </div>
            <div>
              <label for="frpLocalPort" class="field-label">
                本地端口 *
                <InfoTooltip text="本机（或容器映射后）对外提供服务的端口" />
              </label>
              <input
                id="frpLocalPort"
                :value="localPort"
                type="number"
                min="1"
                placeholder="如: 8080"
                required
                :disabled="pending"
                :class="fieldClass"
                @input="updateField('localPort', $event)"
              />
            </div>
          </div>

          <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label for="frpType" class="field-label">
                类型
                <InfoTooltip text="tcp/udp 走端口转发；http/https 可配合域名做虚拟主机" />
              </label>
              <input
                id="frpType"
                :value="type"
                type="text"
                placeholder="tcp / http / https / udp"
                :disabled="pending"
                :class="fieldClass"
                @input="updateField('type', $event)"
              />
            </div>
            <div>
              <label for="frpRemotePort" class="field-label">
                远程端口
                <InfoTooltip text="frps 对外暴露的端口；留空时可由服务端分配" />
              </label>
              <input
                id="frpRemotePort"
                :value="remotePort"
                type="number"
                min="1024"
                max="65535"
                placeholder="如: 20080"
                :disabled="pending"
                :class="fieldClass"
                @input="updateField('remotePort', $event)"
              />
            </div>
          </div>
        </div>

        <div class="rounded-xl border border-slate-200 bg-white p-4">
          <p class="mb-3 text-xs font-semibold tracking-tight text-slate-900">域名（可选）</p>
          <label for="frpDomain" class="field-label">
            域名
            <InfoTooltip text="HTTP/HTTPS 可填，TCP 通常留空；需与 frps 域名/证书配置匹配" />
          </label>
          <input
            id="frpDomain"
            :value="domain"
            type="text"
            placeholder="如: sub.example.com"
            :disabled="pending"
            :class="fieldClass"
            @input="updateField('domain', $event)"
          />
        </div>
      </div>
    </form>

    <template #footer>
      <ModalFooterActions
        cancel-text="取消"
        submit-text="新增代理"
        submitting-text="提交中..."
        :disabled="!enabled"
        :submitting="pending"
        @cancel="emit('close')"
        @submit="emit('submit')"
      />
    </template>
  </BaseModal>
</template>

