<script setup>
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';
import InfoTooltip from '../ui/InfoTooltip.vue';
import ToggleOption from '../ui/ToggleOption.vue';
import { FIELD_INPUT_CLASS as fieldClass } from '../../utils/formStyles';

defineProps({
  visible: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  serverAddr: { type: String, default: '' },
  serverPort: { type: String, default: '7000' },
  vhostHttpPort: { type: String, default: '' },
  adminIp: { type: String, default: '127.0.0.1' },
  adminPort: { type: String, default: '7400' },
  adminUser: { type: String, default: '' },
  adminPassword: { type: String, default: '' },
  adminPasswordSet: { type: Boolean, default: false },
  useDomain: { type: Boolean, default: false },
  domainSuffix: { type: String, default: '' },
});

const emit = defineEmits([
  'close',
  'save',
  'update:serverAddr',
  'update:serverPort',
  'update:vhostHttpPort',
  'update:adminIp',
  'update:adminPort',
  'update:adminUser',
  'update:adminPassword',
  'update:useDomain',
  'update:domainSuffix',
]);

function updateField(field, event) {
  emit(`update:${field}`, event.target.value);
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="偏好设置"
    icon="bolt"
    width="max-w-[880px]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard title="FRPS 连接" description="FRPC 连接服务端建立隧道。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label for="frpServerAddrInput" class="field-label">服务地址</label>
            <input
              id="frpServerAddrInput"
              :value="serverAddr"
              type="text"
              :disabled="saving"
              placeholder="1.2.3.4 或 frps.example.com"
              :class="fieldClass"
              @input="updateField('serverAddr', $event)"
            />
          </div>
          <div>
            <label for="frpServerPortInput" class="field-label">服务端口</label>
            <input
              id="frpServerPortInput"
              :value="serverPort"
              type="number"
              min="1"
              :disabled="saving"
              placeholder="7000"
              :class="fieldClass"
              @input="updateField('serverPort', $event)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="管理面板" description="读取运行状态与健康检查（可选）。">
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label for="frpAdminIpInput" class="field-label">管理地址</label>
            <input
              id="frpAdminIpInput"
              :value="adminIp"
              type="text"
              :disabled="saving"
              placeholder="127.0.0.1"
              :class="fieldClass"
              @input="updateField('adminIp', $event)"
            />
          </div>
          <div>
            <label for="frpAdminPortInput" class="field-label">管理端口</label>
            <input
              id="frpAdminPortInput"
              :value="adminPort"
              type="number"
              min="1"
              :disabled="saving"
              placeholder="7400"
              :class="fieldClass"
              @input="updateField('adminPort', $event)"
            />
          </div>
          <div>
            <label for="frpAdminUserInput" class="field-label">用户名</label>
            <input
              id="frpAdminUserInput"
              :value="adminUser"
              type="text"
              :disabled="saving"
              placeholder="可选"
              :class="fieldClass"
              @input="updateField('adminUser', $event)"
            />
          </div>
          <div>
            <label for="frpAdminPasswordInput" class="field-label">密码</label>
            <input
              id="frpAdminPasswordInput"
              :value="adminPassword"
              type="password"
              :disabled="saving"
              :placeholder="adminPasswordSet ? '已配置，输入新密码可覆盖' : '可选'"
              :class="fieldClass"
              @input="updateField('adminPassword', $event)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="域名模式" description="为 HTTP/HTTPS 代理自动分配子域名。">
        <template #header>
          <span class="rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600">即时生效</span>
        </template>

        <ToggleOption
          label="启用域名模式"
          description="切换后立即下发"
          :model-value="useDomain"
          :disabled="saving"
          @update:modelValue="emit('update:useDomain', $event)"
        />

        <div class="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div>
            <label for="frpVhostHttpPortInput" class="field-label">
              HTTP 入口端口
              <InfoTooltip text="对应 frps 的 vhost_http_port；HTTP/HTTPS 代理经此端口访问" />
            </label>
            <input
              id="frpVhostHttpPortInput"
              :value="vhostHttpPort"
              type="number"
              min="1"
              :disabled="saving"
              placeholder="80，可留空"
              :class="fieldClass"
              @input="updateField('vhostHttpPort', $event)"
            />
          </div>
          <div>
            <label for="frpDomainSuffixInput" class="field-label">
              域名后缀
              <InfoTooltip text="启用后自动分配如 {name}.example.com 的子域名" />
            </label>
            <input
              id="frpDomainSuffixInput"
              :value="domainSuffix"
              type="text"
              :disabled="saving || !useDomain"
              placeholder="example.com"
              :class="fieldClass"
              @input="updateField('domainSuffix', $event)"
            />
          </div>
        </div>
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
