<script setup>
import { inject, ref } from 'vue';
import BuildProgressModal from '../BuildProgressModal.vue';
import BatchCreateModal from '../container/BatchCreateModal.vue';
import CreateContainerForm from '../container/CreateContainerForm.vue';
import { useCreateTab } from '../../composables/useCreateTab';

const switchTab = inject('switchTab', null);
const showBatchModal = ref(false);

function openBatchModal() {
  showBatchModal.value = true;
}

function onBatchCreated() {
  showBatchModal.value = false;
  switchTab?.('containers');
}

const {
  buildPayload,
  form,
  onBuildClose,
  onBuildSuccess,
  resetForm,
  showBuildModal,
  submit,
  validateEnvFormat,
} = useCreateTab();
</script>

<template>
  <section class="space-y-5">
    <div class="rounded-xl border border-slate-200 p-5 md:p-6">
      <div class="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p class="text-[12px] font-medium uppercase tracking-wider text-slate-500">创建向导</p>
          <h2 class="mt-1 text-[24px] font-semibold leading-tight tracking-tight text-slate-900">创建新容器</h2>
        </div>
        <div class="flex flex-wrap items-center gap-2">
          <button
            id="openBatchCreateBtn"
            type="button"
            class="inline-flex h-8 items-center justify-center gap-1.5 rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
            @click="openBatchModal"
          >
            批量创建
          </button>
          <button
            type="button"
            class="inline-flex h-8 items-center justify-center gap-1.5 rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
            @click="switchTab?.('containers')"
          >
            查看容器
          </button>
        </div>
      </div>
    </div>

    <CreateContainerForm
      :form="form"
      :validate-env-format="validateEnvFormat"
      @reset="resetForm"
      @submit="submit"
    />

    <BuildProgressModal
      :visible="showBuildModal"
      :payload="buildPayload"
      @success="onBuildSuccess"
      @close="onBuildClose"
    />

    <BatchCreateModal
      :visible="showBatchModal"
      @close="showBatchModal = false"
      @created="onBatchCreated"
    />

    <BatchCreateModal
      :visible="showBatchModal"
      @close="showBatchModal = false"
      @created="onBatchCreated"
    />
  </section>
</template>
