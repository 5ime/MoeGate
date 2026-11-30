<script setup>
import BaseModal from '../BaseModal.vue';
import SectionCard from '../ui/SectionCard.vue';
import ModalFooterActions from '../ui/ModalFooterActions.vue';

defineProps({
  visible: { type: Boolean, default: false },
  saving: { type: Boolean, default: false },
  imageSource: { type: String, default: '' },
  registries: { type: Array, default: () => [] },
  registriesLoading: { type: Boolean, default: false },
});

const emit = defineEmits([
  'close',
  'save',
  'update:imageSource',
  'add-registry',
  'edit-registry',
  'delete-registry',
  'use-registry-prefix',
]);

const fieldClass =
  'mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition focus:border-slate-400 disabled:cursor-not-allowed disabled:opacity-55';
const ghostBtnClass =
  'inline-flex h-7 items-center rounded-lg border border-slate-200 bg-white px-2 text-[11px] font-medium text-slate-700 transition hover:bg-slate-50';

function registryTitle(item) {
  return item?.name || item?.address || item?.id || '未命名仓库';
}
</script>

<template>
  <BaseModal
    :visible="visible"
    title="镜像源设置"
    subtitle="全局仓库前缀与私有仓库凭证"
    icon="bolt"
    width="max-w-[720px]"
    @close="emit('close')"
  >
    <div class="space-y-4">
      <SectionCard title="仓库前缀" description="拉取与创建时，为未带 registry 的镜像自动补前缀。">
        <label for="imageSourceInput" class="block text-xs font-medium text-slate-600">镜像仓库前缀</label>
        <input
          id="imageSourceInput"
          :value="imageSource"
          type="text"
          :disabled="saving"
          :class="fieldClass"
          placeholder="docker.1ms.run 或 registry.example.com/mirror"
          @input="emit('update:imageSource', $event.target.value)"
        />
        <p class="mt-1.5 text-[11px] leading-4 text-slate-500">留空则使用原始镜像名。</p>
      </SectionCard>

      <SectionCard title="私有仓库" description="匹配地址的镜像拉取时自动鉴权。">
        <template #header>
          <button
            type="button"
            class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-900 bg-slate-900 px-3 text-xs font-medium text-white transition hover:border-slate-700 hover:bg-slate-700"
            :disabled="saving"
            @click="emit('add-registry')"
          >添加仓库</button>
        </template>

        <p v-if="registriesLoading" class="text-xs text-slate-500">正在加载…</p>
        <p v-else-if="!(registries || []).length" class="text-xs text-slate-500">暂无仓库，点击右上角添加。</p>

        <ul v-else class="space-y-2">
          <li
            v-for="item in registries"
            :key="item.id"
            class="rounded-xl border border-slate-200 bg-white px-3 py-3"
          >
            <div class="flex flex-wrap items-start justify-between gap-2">
              <div class="min-w-0">
                <p class="truncate text-sm font-medium text-slate-900">{{ registryTitle(item) }}</p>
                <p class="mt-0.5 truncate text-xs text-slate-500">{{ item.address }}</p>
                <p class="mt-1 text-[11px] text-slate-500">
                  <span>{{ item.password_set ? '已配置密码' : '未配置密码' }}</span>
                  <span v-if="item.username"> · {{ item.username }}</span>
                  <span v-if="item.namespace"> · {{ item.namespace }}</span>
                </p>
                <p v-if="item.remark" class="mt-0.5 text-[11px] text-slate-400">{{ item.remark }}</p>
              </div>
              <div class="flex flex-wrap items-center gap-1.5">
                <button
                  v-if="item.image_prefix"
                  type="button"
                  :class="ghostBtnClass"
                  @click="emit('use-registry-prefix', item)"
                >用作前缀</button>
                <button type="button" :class="ghostBtnClass" @click="emit('edit-registry', item)">编辑</button>
                <button
                  type="button"
                  class="inline-flex h-7 items-center rounded-lg border border-rose-200 bg-white px-2 text-[11px] font-medium text-rose-700 transition hover:bg-rose-50"
                  @click="emit('delete-registry', item)"
                >删除</button>
              </div>
            </div>
          </li>
        </ul>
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
