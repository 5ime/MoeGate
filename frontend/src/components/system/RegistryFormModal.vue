<script setup>
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';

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
    subtitle="配置私有镜像仓库登录信息，拉取匹配地址的镜像时自动使用"
    icon="bolt"
    width="max-w-[640px]"
    z-index="z-[9400]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard title="仓库信息" description="地址与命名空间用于匹配镜像并拼出默认前缀。">
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div class="md:col-span-2">
            <label class="block text-xs font-medium text-slate-600">仓库地址</label>
            <input
              :value="address"
              type="text"
              class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-slate-400"
              placeholder="例：ccr.ccs.tencentyun.com"
              @input="updateField('address', $event)"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600">仓库名</label>
            <input
              :value="name"
              type="text"
              class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-slate-400"
              placeholder="例：testtest"
              @input="updateField('name', $event)"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600">命名空间</label>
            <input
              :value="namespace"
              type="text"
              class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-slate-400"
              placeholder="例：testname"
              @input="updateField('namespace', $event)"
            />
          </div>
        </div>
      </SectionCard>

      <SectionCard title="登录凭证" description="仅服务端保存；列表接口只返回脱敏信息。">
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label class="block text-xs font-medium text-slate-600">用户</label>
            <input
              :value="username"
              type="text"
              autocomplete="username"
              class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-slate-400"
              placeholder="请输入仓库用户"
              @input="updateField('username', $event)"
            />
          </div>
          <div>
            <label class="block text-xs font-medium text-slate-600">密码</label>
            <input
              :value="password"
              type="password"
              autocomplete="new-password"
              class="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-slate-400"
              :placeholder="passwordHint || '请输入仓库密码'"
              @input="updateField('password', $event)"
            />
            <p v-if="passwordHint" class="mt-1.5 text-[11px] text-slate-500">{{ passwordHint }}</p>
          </div>
        </div>
      </SectionCard>

      <SectionCard title="备注" description="可选，仅用于管理识别。">
        <textarea
          :value="remark"
          rows="3"
          class="mt-1 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm outline-none transition focus:border-slate-400"
          placeholder="可选备注"
          @input="updateField('remark', $event)"
        />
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
