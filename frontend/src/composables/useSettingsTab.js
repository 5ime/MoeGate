import { computed, inject, onMounted, ref } from 'vue';
import { storeToRefs } from 'pinia';
import { useAuthStore } from '../stores/authStore';
import { useRegistriesStore } from '../stores/registriesStore';
import { useSettingsStore } from '../stores/settingsStore';
import { useSystemStore } from '../stores/systemStore';
import { useUiStore } from '../stores/uiStore';
import { formatRelativeTime } from '../utils/format';
import { useConfirmAction } from './useConfirmAction';

/** 配置中心统一加载入口，标签页刷新与组件内刷新复用同一套顺序。 */
export async function loadSettingsPanel() {
  const settingsStore = useSettingsStore();
  const registriesStore = useRegistriesStore();
  const systemStore = useSystemStore();
  const authStore = useAuthStore();

  const results = await Promise.allSettled([
    settingsStore.loadContainerDefaultsSetting(),
    settingsStore.loadContainerLimitsSetting(),
    settingsStore.loadImageSourceSetting(),
    settingsStore.loadNetworkingSetting(),
    settingsStore.loadAlertWebhookSetting(),
    settingsStore.loadAccessControlSetting(),
    settingsStore.loadTrafficCaptureSetting(),
    settingsStore.loadComposePolicySetting(),
    settingsStore.loadSecurityLimitsSetting(),
    registriesStore.loadRegistries(),
    systemStore.loadSystemStatus(),
    authStore.loadSessionInfo(),
  ]);
  return results;
}

export function useSettingsTab() {
  const authStore = useAuthStore();
  const settingsStore = useSettingsStore();
  const registriesStore = useRegistriesStore();
  const systemStore = useSystemStore();
  const uiStore = useUiStore();

  const { settings } = storeToRefs(settingsStore);
  const { registries } = storeToRefs(registriesStore);
  const { lastUpdatedAt, statusError } = storeToRefs(systemStore);
  const openImageSourcePreferences = inject('openImageSourcePreferences', null);
  const openNetworkingPreferences = inject('openNetworkingPreferences', null);
  const openSystemPreferences = inject('openSystemPreferences', null);
  const signOutAllSessions = inject('signOutAllSessions', null);

  const loading = ref(false);
  const quotaSaving = ref(false);
  const defaultsSaving = ref(false);
  const trafficSaving = ref(false);
  const composeSaving = ref(false);
  const securitySaving = ref(false);
  const webhookTesting = ref(false);
  const importing = ref(false);
  const exporting = ref(false);
  const ticketIssuing = ref(false);
  const ticketTtlSec = ref('60');
  const issuedTicket = ref(null);
  const partialFailure = ref(false);
  const quota = ref({ maxContainers: '', maxRenewTimes: '' });
  const quotaDirty = ref(false);
  const defaults = ref({
    maxTime: String(settings.value.containerDefaults.maxTime ?? ''),
    minPort: String(settings.value.containerDefaults.minPort ?? ''),
    maxPort: String(settings.value.containerDefaults.maxPort ?? ''),
    memoryLimit: String(settings.value.containerDefaults.memoryLimit ?? ''),
    cpuLimit: settings.value.containerDefaults.cpuLimit == null ? '' : String(settings.value.containerDefaults.cpuLimit),
    cpuShares: String(settings.value.containerDefaults.cpuShares ?? ''),
  });
  const defaultsDirty = ref(false);
  const traffic = ref({
    enabled: !!settings.value.trafficCapture.enabled,
    defaultCapture: !!settings.value.trafficCapture.defaultCapture,
    retentionHours: String(settings.value.trafficCapture.retentionHours ?? ''),
    quotaMb: String(settings.value.trafficCapture.quotaMb ?? ''),
    filter: String(settings.value.trafficCapture.filter ?? ''),
    rotateMb: String(settings.value.trafficCapture.rotateMb ?? ''),
    maxFiles: String(settings.value.trafficCapture.maxFiles ?? ''),
  });
  const trafficDirty = ref(false);
  const compose = ref({
    policy: String(settings.value.composePolicy.policy || 'ctf'),
    unsupported: String(settings.value.composePolicy.unsupported || 'warn'),
    dependencyWaitSec: String(settings.value.composePolicy.dependencyWaitSec ?? 20),
  });
  const composeDirty = ref(false);
  const security = ref({
    rateLimitPerMin: String(settings.value.securityLimits.rateLimitPerMin ?? ''),
    authFailureLimitPerMin: String(settings.value.securityLimits.authFailureLimitPerMin ?? ''),
    sessionTtlSec: String(settings.value.securityLimits.sessionTtlSec ?? ''),
  });
  const securityDirty = ref(false);
  let partialFailureNotified = false;

  const { confirmModal, requestConfirm, onConfirm, onCancelConfirm } = useConfirmAction();

  const containerDefaults = computed(() => settings.value.containerDefaults);
  const webhookSet = computed(() => !!settings.value.alerts.webhookUrlSet);
  const webhookMasked = computed(() => settings.value.alerts.webhookUrlMasked || '');
  const webhookTimeout = computed(() => settings.value.alerts.webhookTimeout);
  const alertCategorySummary = computed(() => {
    const enabled = new Set(settings.value.alerts.enabledCategories || []);
    const labels = (settings.value.alerts.availableCategories || [])
      .filter((item) => enabled.has(item.id))
      .map((item) => item.label);
    if (!labels.length) return '未启用';
    return labels.join('、');
  });
  const allowedIpCount = computed(() => settings.value.accessControl.allowedIps.length);
  const registryCount = computed(() => registries.value.length);
  const updatedAtText = computed(() => formatRelativeTime(lastUpdatedAt.value));

  function syncQuotaInputs(force = false) {
    // 自动刷新不能覆盖用户正在编辑的配额输入
    if (quotaDirty.value && !force) return;
    quota.value.maxContainers = String(settings.value.containerLimits.maxContainers ?? '');
    quota.value.maxRenewTimes = String(settings.value.containerLimits.maxRenewTimes ?? '');
  }

  function syncDefaultsInputs(force = false) {
    // 同上：正在编辑的默认值不跟着自动刷新跳
    if (defaultsDirty.value && !force) return;
    const current = settings.value.containerDefaults;
    defaults.value.maxTime = String(current.maxTime ?? '');
    defaults.value.minPort = String(current.minPort ?? '');
    defaults.value.maxPort = String(current.maxPort ?? '');
    defaults.value.memoryLimit = String(current.memoryLimit ?? '');
    defaults.value.cpuLimit = current.cpuLimit == null ? '' : String(current.cpuLimit);
    defaults.value.cpuShares = String(current.cpuShares ?? '');
  }

  function syncTrafficInputs(force = false) {
    if (trafficDirty.value && !force) return;
    const current = settings.value.trafficCapture;
    traffic.value.enabled = !!current.enabled;
    traffic.value.defaultCapture = !!current.defaultCapture;
    traffic.value.retentionHours = String(current.retentionHours ?? '');
    traffic.value.quotaMb = String(current.quotaMb ?? '');
    traffic.value.filter = String(current.filter ?? '');
    traffic.value.rotateMb = String(current.rotateMb ?? '');
    traffic.value.maxFiles = String(current.maxFiles ?? '');
  }

  function syncComposeInputs(force = false) {
    if (composeDirty.value && !force) return;
    compose.value.policy = String(settings.value.composePolicy.policy || 'ctf');
    compose.value.unsupported = String(settings.value.composePolicy.unsupported || 'warn');
    compose.value.dependencyWaitSec = String(settings.value.composePolicy.dependencyWaitSec ?? 20);
  }

  function syncSecurityInputs(force = false) {
    if (securityDirty.value && !force) return;
    const current = settings.value.securityLimits;
    security.value.rateLimitPerMin = String(current.rateLimitPerMin ?? '');
    security.value.authFailureLimitPerMin = String(current.authFailureLimitPerMin ?? '');
    security.value.sessionTtlSec = String(current.sessionTtlSec ?? '');
  }

  async function loadAll({ silent = false } = {}) {
    if (!silent) loading.value = true;
    try {
      const results = await loadSettingsPanel();
      partialFailure.value = results.some((item) => item.status === 'rejected');
      syncQuotaInputs();
      syncDefaultsInputs();
      syncTrafficInputs();
      syncComposeInputs();
      syncSecurityInputs();
      if (!silent && partialFailure.value && !partialFailureNotified) {
        partialFailureNotified = true;
        uiStore.showMessage('部分配置读取失败，页面显示可能不完整', 'warning');
      }
      if (!partialFailure.value) partialFailureNotified = false;
    } finally {
      if (!silent) loading.value = false;
    }
  }

  async function saveDefaults() {
    const maxTime = Number.parseInt(defaults.value.maxTime, 10);
    const minPort = Number.parseInt(defaults.value.minPort, 10);
    const maxPort = Number.parseInt(defaults.value.maxPort, 10);
    const cpuShares = Number.parseInt(defaults.value.cpuShares, 10);
    const memoryLimit = String(defaults.value.memoryLimit || '').trim();
    const cpuLimitRaw = String(defaults.value.cpuLimit ?? '').trim();

    if (!Number.isFinite(maxTime) || maxTime <= 0) {
      uiStore.showMessage('最大运行时长需为正整数（秒）', 'error');
      return;
    }
    if (!Number.isFinite(minPort) || minPort < 1024) {
      uiStore.showMessage('起始端口需为不小于 1024 的整数', 'error');
      return;
    }
    if (!Number.isFinite(maxPort) || maxPort > 65535) {
      uiStore.showMessage('结束端口需为不大于 65535 的整数', 'error');
      return;
    }
    if (minPort >= maxPort) {
      uiStore.showMessage('起始端口需小于结束端口', 'error');
      return;
    }
    if (!memoryLimit) {
      uiStore.showMessage('内存限制不能为空，示例：512m / 2g', 'error');
      return;
    }
    if (!Number.isFinite(cpuShares) || cpuShares < 0) {
      uiStore.showMessage('CPU Shares 需为非负整数', 'error');
      return;
    }

    let cpuLimit = null;
    if (cpuLimitRaw) {
      cpuLimit = Number(cpuLimitRaw);
      if (!Number.isFinite(cpuLimit) || cpuLimit <= 0) {
        uiStore.showMessage('CPU 限制需为大于 0 的数字，留空表示不限制', 'error');
        return;
      }
    }

    defaultsSaving.value = true;
    try {
      const result = await settingsStore.saveContainerDefaultsSetting({
        max_time: maxTime,
        min_port: minPort,
        max_port: maxPort,
        memory_limit: memoryLimit,
        cpu_limit: cpuLimit,
        cpu_shares: cpuShares,
      });
      defaultsDirty.value = false;
      syncDefaultsInputs(true);
      uiStore.showMessage(String(result?.msg || '容器默认配置已更新'), 'success');
    } catch (error) {
      uiStore.showMessage(error.message || '容器默认配置更新失败', 'error');
    } finally {
      defaultsSaving.value = false;
    }
  }

  function markDefaultsDirty() {
    defaultsDirty.value = true;
  }

  async function saveQuota() {
    const maxContainers = Number.parseInt(quota.value.maxContainers, 10);
    const maxRenewTimes = Number.parseInt(quota.value.maxRenewTimes, 10);
    if (!Number.isFinite(maxContainers) || maxContainers <= 0) {
      uiStore.showMessage('最大容器数需为正整数', 'error');
      return;
    }
    if (!Number.isFinite(maxRenewTimes) || maxRenewTimes < 0) {
      uiStore.showMessage('最大续期次数需为非负整数', 'error');
      return;
    }

    quotaSaving.value = true;
    try {
      const result = await settingsStore.saveContainerLimitsSetting(maxContainers, maxRenewTimes);
      quotaDirty.value = false;
      syncQuotaInputs(true);
      uiStore.showMessage(String(result?.msg || '容器配额已更新'), 'success');
    } catch (error) {
      uiStore.showMessage(error.message || '容器配额更新失败', 'error');
    } finally {
      quotaSaving.value = false;
    }
  }

  function markQuotaDirty() {
    quotaDirty.value = true;
  }

  function markTrafficDirty() {
    trafficDirty.value = true;
  }

  function markComposeDirty() {
    composeDirty.value = true;
  }

  function markSecurityDirty() {
    securityDirty.value = true;
  }

  async function saveTraffic() {
    const retentionHours = Number.parseInt(traffic.value.retentionHours, 10);
    const quotaMb = Number.parseInt(traffic.value.quotaMb, 10);
    const rotateMb = Number.parseInt(traffic.value.rotateMb, 10);
    const maxFiles = Number.parseInt(traffic.value.maxFiles, 10);

    if (!Number.isFinite(retentionHours) || retentionHours < 0) {
      uiStore.showMessage('保留时长需为非负整数（小时，0 表示不自动清理）', 'error');
      return;
    }
    if (!Number.isFinite(quotaMb) || quotaMb < 0) {
      uiStore.showMessage('配额需为非负整数（MB，0 表示不限制）', 'error');
      return;
    }
    if (!Number.isFinite(rotateMb) || rotateMb <= 0) {
      uiStore.showMessage('轮转大小需为正整数（MB）', 'error');
      return;
    }
    if (!Number.isFinite(maxFiles) || maxFiles <= 0) {
      uiStore.showMessage('最大文件数需为正整数', 'error');
      return;
    }

    trafficSaving.value = true;
    try {
      const result = await settingsStore.saveTrafficCaptureSetting({
        enabled: !!traffic.value.enabled,
        default_capture: !!traffic.value.defaultCapture,
        retention_hours: retentionHours,
        quota_mb: quotaMb,
        filter: String(traffic.value.filter || '').trim(),
        rotate_mb: rotateMb,
        max_files: maxFiles,
      });
      trafficDirty.value = false;
      syncTrafficInputs(true);
      uiStore.showMessage(String(result?.msg || '流量取证设置已更新'), 'success');
    } catch (error) {
      uiStore.showMessage(error.message || '流量取证设置更新失败', 'error');
    } finally {
      trafficSaving.value = false;
    }
  }

  async function saveCompose() {
    const policy = String(compose.value.policy || '').trim().toLowerCase();
    const unsupported = String(compose.value.unsupported || '').trim().toLowerCase();
    const dependencyWaitSec = Number.parseInt(compose.value.dependencyWaitSec, 10);
    if (!['ctf', 'strict'].includes(policy)) {
      uiStore.showMessage('Compose 策略仅支持 ctf 或 strict', 'error');
      return;
    }
    if (!['warn', 'error'].includes(unsupported)) {
      uiStore.showMessage('不支持字段处理仅支持 warn 或 error', 'error');
      return;
    }
    if (!Number.isInteger(dependencyWaitSec) || dependencyWaitSec < 0 || dependencyWaitSec > 300) {
      uiStore.showMessage('依赖就绪等待须为 0-300 的整数秒', 'error');
      return;
    }

    composeSaving.value = true;
    try {
      const result = await settingsStore.saveComposePolicySetting({
        policy,
        unsupported,
        dependency_wait_sec: dependencyWaitSec,
      });
      composeDirty.value = false;
      syncComposeInputs(true);
      uiStore.showMessage(String(result?.msg || 'Compose 策略已更新'), 'success');
    } catch (error) {
      uiStore.showMessage(error.message || 'Compose 策略更新失败', 'error');
    } finally {
      composeSaving.value = false;
    }
  }

  async function saveSecurity() {
    const rateLimitPerMin = Number.parseInt(security.value.rateLimitPerMin, 10);
    const authFailureLimitPerMin = Number.parseInt(security.value.authFailureLimitPerMin, 10);
    const sessionTtlSec = Number.parseInt(security.value.sessionTtlSec, 10);

    if (!Number.isFinite(rateLimitPerMin) || rateLimitPerMin <= 0) {
      uiStore.showMessage('全局限流需为正整数', 'error');
      return;
    }
    if (!Number.isFinite(authFailureLimitPerMin) || authFailureLimitPerMin <= 0) {
      uiStore.showMessage('认证失败限流需为正整数', 'error');
      return;
    }
    if (!Number.isFinite(sessionTtlSec) || sessionTtlSec < 60) {
      uiStore.showMessage('会话有效期至少 60 秒', 'error');
      return;
    }

    securitySaving.value = true;
    try {
      const result = await settingsStore.saveSecurityLimitsSetting({
        rate_limit_per_min: rateLimitPerMin,
        auth_failure_limit_per_min: authFailureLimitPerMin,
        session_ttl_sec: sessionTtlSec,
      });
      securityDirty.value = false;
      syncSecurityInputs(true);
      uiStore.showMessage(String(result?.msg || '限流与会话设置已更新'), 'success');
    } catch (error) {
      uiStore.showMessage(error.message || '限流与会话设置更新失败', 'error');
    } finally {
      securitySaving.value = false;
    }
  }


  async function exportSettings() {
    if (exporting.value) return;
    exporting.value = true;
    try {
      const data = await settingsStore.exportSettings();
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `moegate-settings-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      uiStore.showMessage('配置已导出（不含 API Key、Webhook 地址与仓库密码）', 'success');
    } catch (error) {
      uiStore.showMessage(error?.message || '导出配置失败', 'error');
    } finally {
      exporting.value = false;
    }
  }

  async function importSettingsFile(file) {
    if (!file || importing.value) return;

    let parsed = null;
    try {
      parsed = JSON.parse(await file.text());
    } catch {
      uiStore.showMessage('文件不是合法 JSON', 'error');
      return;
    }

    requestConfirm(
      '导入配置',
      '将覆盖容器默认值、WebUI、网络地址池、镜像源与访问白名单；API Key、Webhook 地址与仓库密码不在导入范围内。',
      async () => {
        importing.value = true;
        try {
          const result = await settingsStore.importSettings(parsed);
          await loadAll({ silent: true });
          const errors = result?.data?.errors || [];
          uiStore.showMessage(String(result?.msg || '配置导入完成'), errors.length ? 'warning' : 'success');
        } catch (error) {
          uiStore.showMessage(error?.message || '导入配置失败', 'error');
        } finally {
          importing.value = false;
        }
      },
      false,
    );
  }

  async function sendWebhookTest() {
    webhookTesting.value = true;
    try {
      const result = await settingsStore.sendAlertWebhookTest();
      uiStore.showMessage(String(result?.msg || '测试消息已发送'), result?.data?.sent ? 'success' : 'warning');
    } catch (error) {
      uiStore.showMessage(error.message || '发送测试消息失败', 'error');
    } finally {
      webhookTesting.value = false;
    }
  }

  function openPreferences(opener) {
    if (typeof opener !== 'function') {
      uiStore.showMessage('该配置入口暂不可用', 'error');
      return;
    }
    return Promise.resolve(opener()).catch((error) => {
      uiStore.showMessage(error?.message || '打开配置失败', 'error');
    });
  }

  function confirmSignOutAll() {
    requestConfirm(
      '吊销全部会话',
      '所有已签发的登录会话都会立即失效，包括其他浏览器与设备。确定继续吗？',
      async () => {
        try {
          if (typeof signOutAllSessions === 'function') {
            await signOutAllSessions();
          } else {
            await authStore.logoutAll();
          }
          uiStore.showMessage('已吊销全部会话，请重新登录', 'success');
        } catch (error) {
          uiStore.showMessage(error?.message || '吊销会话失败', 'error');
        }
      },
      true,
    );
  }

  async function issueLoginTicketLink() {
    if (ticketIssuing.value) return;
    const ttl = Number.parseInt(ticketTtlSec.value, 10);
    if (!Number.isFinite(ttl) || ttl < 5 || ttl > 300) {
      uiStore.showMessage('登录票有效期须在 5–300 秒', 'error');
      return;
    }
    ticketIssuing.value = true;
    try {
      const panelBase = `${window.location.origin}${window.location.pathname || '/'}`.replace(/\/+$/, '') || window.location.origin;
      const data = await authStore.createLoginTicket({ ttlSec: ttl, panelBase });
      issuedTicket.value = data;
      uiStore.showMessage(`登录票已签发（${data?.expires_in ?? ttl} 秒内有效）`, 'success');
    } catch (error) {
      uiStore.showMessage(error?.message || '签发登录票失败', 'error');
    } finally {
      ticketIssuing.value = false;
    }
  }

  async function copyIssuedLoginUrl() {
    const url = String(issuedTicket.value?.login_url || '').trim();
    if (!url) {
      uiStore.showMessage('暂无可复制的登录链接', 'warning');
      return;
    }
    try {
      await navigator.clipboard.writeText(url);
      uiStore.showMessage('登录链接已复制', 'success');
    } catch {
      uiStore.showMessage('复制失败，请手动选中链接', 'error');
    }
  }

  onMounted(() => {
    // 标签切换时组件会重建，这里补齐首次进入的配额输入与部分失败状态
    void loadAll({ silent: true });
  });

  return {
    loading,
    quotaSaving,
    defaultsSaving,
    trafficSaving,
    composeSaving,
    securitySaving,
    webhookTesting,
    importing,
    exporting,
    ticketIssuing,
    ticketTtlSec,
    issuedTicket,
    partialFailure,
    quota,
    quotaDirty,
    defaults,
    defaultsDirty,
    traffic,
    trafficDirty,
    compose,
    composeDirty,
    security,
    securityDirty,
    containerDefaults,
    webhookSet,
    webhookMasked,
    webhookTimeout,
    alertCategorySummary,
    allowedIpCount,
    registryCount,
    updatedAtText,
    imageSource: computed(() => settings.value.imageSource),
    allowBuildImageReuse: computed(() => settings.value.allowBuildImageReuse !== false),
    networking: computed(() => settings.value.networking),
    trafficStorageReady: computed(() => !!settings.value.trafficCapture.storageReady),
    statusError,
    confirmModal,
    onConfirm,
    onCancelConfirm,
    loadAll,
    saveQuota,
    markQuotaDirty,
    saveDefaults,
    markDefaultsDirty,
    saveTraffic,
    markTrafficDirty,
    saveCompose,
    markComposeDirty,
    saveSecurity,
    markSecurityDirty,
    sendWebhookTest,
    openImageSource: () => openPreferences(openImageSourcePreferences),
    openNetworking: () => openPreferences(openNetworkingPreferences),
    openAlerts: () => openPreferences(openSystemPreferences),
    confirmSignOutAll,
    issueLoginTicketLink,
    copyIssuedLoginUrl,
    exportSettings,
    importSettingsFile,
  };
}
