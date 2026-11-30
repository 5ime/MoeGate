<script setup>
import { computed } from 'vue';
import LoginOverlay from './components/auth/LoginOverlay.vue';
import ConfirmModal from './components/ConfirmModal.vue';
import ErrorBoundary from './components/common/ErrorBoundary.vue';
import WebUiSettingsModal from './components/layout/WebUiSettingsModal.vue';
import ImageSourcePreferencesModal from './components/system/ImageSourcePreferencesModal.vue';
import RegistryFormModal from './components/system/RegistryFormModal.vue';
import NetworkingPreferencesModal from './components/system/NetworkingPreferencesModal.vue';
import SystemPreferencesModal from './components/system/SystemPreferencesModal.vue';
import { useAppShell } from './composables/useAppShell';
import { storeToRefs } from 'pinia';
import { useSystemStore } from './stores/systemStore';
import { formatUptime } from './utils/format';

const systemStore = useSystemStore();
const { systemStatus } = storeToRefs(systemStore);

const uptimeText = computed(() => {
  const seconds = Number(systemStatus.value?.uptime_seconds);
  if (!Number.isFinite(seconds) || seconds <= 0) return '';
  return formatUptime(seconds);
});

const {
  currentYear,
  tabs,
  activeTab,
  activeTabKey,
  message,
  messageType,
  loggedIn,
  tabNavEl,
  tabIndicatorAnimated,
  tabIndicatorStyle,
  tabTransitionName,
  setTabEl,
  switchTab,
  activeTabComponent,
  activeTabProps,
  initialLoading,
  serviceState,
  loginOverlayRef,
  authApiKey,
  authApiBase,
  authApiKeyVisible,
  loginPending,
  authStorageHint,
  confirmModal,
  onLogin,
  onCancelConfirm,
  onConfirm,
  apiBaseDisplay,
  pollDisplay,
  onLogout,
  openSettings,
  showSettings,
  settingsApiBase,
  settingsPollSec,
  settingsCurrentApiKey,
  settingsNewApiKey,
  changePasswordPending,
  fillSuggestedApiKey,
  closeSettings,
  saveSettings,
  showImageSourcePreferences,
  imageSourcePreferencesSaving,
  imageSourceInput,
  registries,
  registriesLoading,
  showRegistryForm,
  registryFormSaving,
  registryEditingId,
  registryForm,
  registryConfirmModal,
  closeImageSourcePreferences,
  saveImageSourcePreferences,
  openAddRegistry,
  openEditRegistry,
  closeRegistryForm,
  saveRegistryForm,
  confirmDeleteRegistry,
  useRegistryAsPrefix,
  onRegistryConfirm,
  onRegistryCancelConfirm,
  showNetworkingPreferences,
  networkingPreferencesSaving,
  composeManagedSubnetPool,
  composeManagedSubnetPrefix,
  closeNetworkingPreferences,
  saveNetworkingPreferences,
  showSystemPreferences,
  systemPreferencesSaving,
  systemTestSending,
  webhookUrl,
  webhookUrlSet,
  webhookUrlMasked,
  webhookTimeout,
  webhookUrlTouched,
  allowedIpsText,
  closeSystemPreferences,
  saveSystemPreferences,
  sendSystemWebhookTest,
} = useAppShell();

const serviceToneClass = computed(() => ({
  ok: 'border-emerald-200 bg-emerald-50 text-emerald-700',
  warn: 'border-amber-200 bg-amber-50 text-amber-800',
  error: 'border-rose-200 bg-rose-50 text-rose-700',
  idle: 'border-slate-200 bg-white text-slate-500',
}[serviceState.value?.tone] || 'border-slate-200 bg-white text-slate-500'));

const serviceDotClass = computed(() => ({
  ok: 'bg-emerald-600',
  warn: 'bg-amber-500',
  error: 'bg-rose-600',
  idle: 'bg-slate-400',
}[serviceState.value?.tone] || 'bg-slate-400'));
</script>

<template>
  <div class="relative min-h-screen px-4 py-6 md:px-6 md:py-8">
    <transition name="overlay-fade">
      <div v-if="initialLoading" class="fixed inset-0 z-[9500] flex items-center justify-center bg-[radial-gradient(circle_at_50%_42%,rgba(255,255,255,0.18),rgba(255,255,255,0)_48%),linear-gradient(165deg,rgba(12,13,17,0.44),rgba(17,18,20,0.35))] backdrop-blur-[8px] saturate-[108%]" role="status" aria-live="polite" aria-label="正在加载">
        <div class="text-center">
          <div class="relative mx-auto h-[54px] w-[54px] max-md:h-[46px] max-md:w-[46px]" aria-hidden="true">
            <span class="absolute inset-0 rounded-full border-[1.5px] border-white/80 animate-[loadingRingSpin_1.45s_cubic-bezier(0.65,0,0.35,1)_infinite]"></span>
            <span class="absolute inset-[8px] rounded-full border-[1.2px] border-white/80 opacity-60 animate-[loadingRingSpin_1.85s_cubic-bezier(0.65,0,0.35,1)_infinite] [animation-direction:reverse]"></span>
            <span class="absolute left-1/2 top-1/2 h-[7px] w-[7px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-white/95 animate-[loadingCorePulse_1.05s_ease-in-out_infinite] max-md:h-[6px] max-md:w-[6px]"></span>
          </div>
          <p class="mt-[10px] whitespace-nowrap text-[12px] font-medium uppercase tracking-[0.16em] text-white/90 max-md:tracking-[0.12em]">正在准备控制台</p>
        </div>
      </div>
    </transition>

    <LoginOverlay
      ref="loginOverlayRef"
      :visible="!loggedIn"
      v-model:auth-api-key="authApiKey"
      v-model:auth-api-base="authApiBase"
      v-model:auth-api-key-visible="authApiKeyVisible"
      :login-pending="loginPending"
      :auth-storage-hint="authStorageHint"
      @submit="onLogin"
    />

    <div class="relative z-[1] mx-auto max-w-[1260px] rounded-[24px] border border-slate-200 bg-white shadow-[0_8px_30px_-12px_rgba(10,12,18,0.15)]">
      <header class="border-b border-slate-100 px-6 py-6 md:px-8">
        <div class="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h1 class="text-[30px] font-semibold tracking-tight text-slate-900">MoeGate 控制台</h1>
            <div class="relative mt-1 min-h-[1.25rem]">
              <transition name="fade-soft" mode="out-in">
                <p :key="activeTab.desc" class="text-sm text-slate-500">{{ activeTab.desc }}</p>
              </transition>
            </div>
            <div class="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-500">
              <span
                class="inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors duration-300"
                :class="serviceToneClass"
                :title="serviceState.title"
              >
                <i class="inline-block h-1.5 w-1.5 rounded-full transition-colors duration-300" :class="serviceDotClass" aria-hidden="true"></i>
                {{ serviceState.label }}
              </span>
              <span class="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-600">API Base: {{ apiBaseDisplay }}</span>
              <span class="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-slate-600">自动刷新: {{ pollDisplay }}</span>
            </div>
          </div>
          <div class="flex w-full flex-wrap items-center gap-3 lg:w-auto">
            <button id="openWebUiSettingsBtn" type="button" class="inline-flex h-9 items-center justify-center gap-1.5 rounded-[10px] border border-slate-200 bg-white px-3.5 text-sm font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55" @click="openSettings">WebUI 设置</button>
            <button id="logoutBtn" class="inline-flex h-9 items-center justify-center gap-1.5 rounded-[10px] border border-slate-200 bg-white px-3.5 text-sm font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55" @click="onLogout">退出登录</button>
          </div>
        </div>
      </header>

      <div class="tab-nav-wrap border-b border-slate-100 px-6 md:px-8">
        <div class="flex flex-wrap items-center justify-between gap-2 py-3">
          <div ref="tabNavEl" class="relative isolate flex gap-2 overflow-x-auto scroll-smooth py-0 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
          <div
            class="pointer-events-none absolute top-1/2 -z-10 rounded-[12px] border border-slate-300 bg-white shadow-[0_10px_24px_-18px_rgba(12,14,18,0.4)]"
            :class="tabIndicatorAnimated ? 'transition-[left,width,opacity] duration-[320ms] ease-[cubic-bezier(0.32,0.72,0,1)]' : ''"
            :style="{ opacity: tabIndicatorStyle.opacity, left: tabIndicatorStyle.left, width: tabIndicatorStyle.width, height: tabIndicatorStyle.height, transform: 'translateY(-50%)' }"
            aria-hidden="true"
          ></div>
          <button
            v-for="tab in tabs"
            :key="tab.key"
            :data-tab="tab.key"
            class="relative z-10 inline-flex h-[38px] shrink-0 items-center justify-center rounded-[12px] border border-transparent bg-transparent px-3.5 text-sm font-medium text-slate-500 transition-[color,background-color,border-color,transform] duration-200 hover:border-slate-200 hover:bg-slate-50 hover:text-slate-900 active:scale-[0.98]"
            :class="activeTabKey === tab.key ? 'text-slate-900' : ''"
            :aria-current="activeTabKey === tab.key ? 'page' : undefined"
            :ref="(el) => setTabEl(tab.key, el)"
            @click="switchTab(tab.key)"
          >
            {{ tab.label }}
          </button>
          </div>
        </div>
      </div>

      <div class="relative overflow-x-hidden p-6 md:p-9">
        <transition :name="tabTransitionName" mode="out-in">
          <KeepAlive :max="8">
            <div :key="activeTabKey" class="tab-page-panel">
              <ErrorBoundary>
                <component :is="activeTabComponent" v-bind="activeTabProps" />
              </ErrorBoundary>
            </div>
          </KeepAlive>
        </transition>
      </div>
    </div>

    <footer class="mx-auto mt-6 max-w-[1260px] px-2 text-[11px] text-slate-500">
      <div class="flex flex-col gap-2 border-t border-slate-100 pt-3 md:flex-row md:items-center md:justify-between">
        <div class="text-center md:text-left">
          <div class="flex flex-wrap items-center justify-center gap-1.5 md:justify-start">
            <span class="font-medium">
              &copy; {{ currentYear }}
              <a
                href="https://github.com/5ime/moegate"
                target="_blank"
                rel="noreferrer"
                class="ml-1 underline-offset-2 hover:underline"
              >
                MoeGate
              </a>
            </span>
            <span>·</span>
            <span class="uppercase tracking-[0.12em] text-[10px]">Console</span>
            <span
              v-if="systemStatus?.app_version"
              class="ml-1 inline-flex items-center rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-slate-600"
            >v{{ systemStatus.app_version }}</span>
            <template v-if="uptimeText">
              <span>·</span>
              <span class="text-[10px] text-slate-500">已运行 {{ uptimeText }}</span>
            </template>
          </div>
          <p class="mt-1 text-[10px] text-slate-500/80">
            轻量级 Docker 容器控制台，专注简单、稳定、可视化。
          </p>
        </div>
        <div class="flex flex-col items-center gap-1 text-[10px] md:items-end md:text-right">
          <div class="flex flex-wrap items-center justify-center gap-1.5 md:justify-end">
            <span class="font-medium">开发者</span>
            <span>·</span>
            <a
              href="https://5ime.cn"
              target="_blank"
              rel="noreferrer"
              class="underline-offset-2 hover:underline"
            >
              <span class="font-medium">iami233</span>
            </a>
          </div>
          <p class="text-[10px] text-slate-500/80">
            永远相信美好的事情即将发生
          </p>
        </div>
      </div>
    </footer>

    <WebUiSettingsModal
      :visible="showSettings"
      v-model:api-base="settingsApiBase"
      v-model:poll-sec="settingsPollSec"
      v-model:current-api-key="settingsCurrentApiKey"
      v-model:new-api-key="settingsNewApiKey"
      :change-password-pending="changePasswordPending"
      @close="closeSettings"
      @save="saveSettings"
      @generate-api-key="fillSuggestedApiKey"
    />

    <ConfirmModal
      :visible="confirmModal.open"
      :title="confirmModal.title"
      :message="confirmModal.message"
      :danger="confirmModal.danger"
      :loading="confirmModal.loading"
      confirm-text="退出登录"
      @confirm="onConfirm"
      @cancel="onCancelConfirm"
    />

    <ImageSourcePreferencesModal
      :visible="showImageSourcePreferences"
      :saving="imageSourcePreferencesSaving"
      v-model:image-source="imageSourceInput"
      :registries="registries"
      :registries-loading="registriesLoading"
      @close="closeImageSourcePreferences"
      @save="saveImageSourcePreferences"
      @add-registry="openAddRegistry"
      @edit-registry="openEditRegistry"
      @delete-registry="confirmDeleteRegistry"
      @use-registry-prefix="useRegistryAsPrefix"
    />

    <RegistryFormModal
      :visible="showRegistryForm"
      :title="registryEditingId ? '编辑仓库' : '添加仓库'"
      :saving="registryFormSaving"
      :password-hint="registryEditingId ? '留空则保留原密码' : ''"
      v-model:address="registryForm.address"
      v-model:name="registryForm.name"
      v-model:username="registryForm.username"
      v-model:password="registryForm.password"
      v-model:namespace="registryForm.namespace"
      v-model:remark="registryForm.remark"
      @close="closeRegistryForm"
      @save="saveRegistryForm"
    />

    <ConfirmModal
      :visible="registryConfirmModal.open"
      :title="registryConfirmModal.title"
      :message="registryConfirmModal.message"
      :danger="registryConfirmModal.danger"
      :loading="registryConfirmModal.loading"
      @confirm="onRegistryConfirm"
      @cancel="onRegistryCancelConfirm"
    />

    <NetworkingPreferencesModal
      :visible="showNetworkingPreferences"
      :saving="networkingPreferencesSaving"
      v-model:compose-managed-subnet-pool="composeManagedSubnetPool"
      v-model:compose-managed-subnet-prefix="composeManagedSubnetPrefix"
      @close="closeNetworkingPreferences"
      @save="saveNetworkingPreferences"
    />

    <SystemPreferencesModal
      :visible="showSystemPreferences"
      :saving="systemPreferencesSaving"
      :test-sending="systemTestSending"
      v-model:webhook-url="webhookUrl"
      :webhook-url-set="webhookUrlSet"
      :webhook-url-masked="webhookUrlMasked"
      v-model:webhook-timeout="webhookTimeout"
      v-model:allowed-ips-text="allowedIpsText"
      @webhook-url-touched="webhookUrlTouched = true"
      @close="closeSystemPreferences"
      @save="saveSystemPreferences"
      @send-test="sendSystemWebhookTest"
    />

    <Teleport to="body">
      <transition name="toast">
        <div
          v-if="message"
          class="toast-notification"
          :class="`toast-${messageType || 'info'}`"
        >
          <div class="toast-icon">
            <svg v-if="messageType === 'success'" class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>
            <svg v-else-if="messageType === 'error'" class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>
            <svg v-else-if="messageType === 'warning'" class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>
            <svg v-else class="h-4 w-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>
          </div>
          <span class="toast-text">{{ message }}</span>
        </div>
      </transition>
    </Teleport>
  </div>
</template>
