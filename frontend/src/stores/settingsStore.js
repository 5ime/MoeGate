import { ref } from 'vue';
import { defineStore } from 'pinia';
import { apiRequest } from '../api/client';

export const useSettingsStore = defineStore('settings', () => {
  const settings = ref({
    imageSource: '',
    allowBuildImageReuse: true,
    networking: {
      composeManagedSubnetPool: '172.30.0.0/16',
      composeManagedSubnetPrefix: 24,
    },
    alerts: {
      webhookUrl: '',
      webhookUrlSet: false,
      webhookUrlMasked: '',
      webhookTimeout: 5,
      enabledCategories: [],
      availableCategories: [],
    },
    accessControl: {
      allowedIps: [],
      enabled: false,
    },
    containerLimits: {
      maxContainers: 30,
      maxRenewTimes: 3,
    },
    webui: {
      apiBase: '',
      pollIntervalSec: 30,
    },
    containerDefaults: {
      maxTime: 3600,
      minPort: 20000,
      maxPort: 30000,
      memoryLimit: '512m',
      cpuLimit: null,
      cpuShares: 1024,
    },
    trafficCapture: {
      enabled: false,
      defaultCapture: false,
      retentionHours: 168,
      quotaMb: 1024,
      filter: '',
      rotateMb: 64,
      maxFiles: 8,
      storageReady: false,
    },
    composePolicy: {
      policy: 'ctf',
      unsupported: 'warn',
      dependencyWaitSec: 20,
    },
    securityLimits: {
      rateLimitPerMin: 60,
      authFailureLimitPerMin: 10,
      sessionTtlSec: 86400,
    },
  });

  async function loadImageSourceSetting() {
    const result = await apiRequest('/settings/image-source');
    const value = String(result?.data?.image_source || '');
    const allowReuse = result?.data?.allow_build_image_reuse !== false;
    settings.value.imageSource = value;
    settings.value.allowBuildImageReuse = allowReuse;
    return { imageSource: value, allowBuildImageReuse: allowReuse };
  }

  async function loadNetworkingSetting() {
    const result = await apiRequest('/settings/networking');
    const data = result?.data || {};
    const pool = String(data.compose_managed_subnet_pool || '172.30.0.0/16');
    const prefix = Number.isFinite(Number(data.compose_managed_subnet_prefix))
      ? Number(data.compose_managed_subnet_prefix)
      : 24;
    settings.value.networking.composeManagedSubnetPool = pool;
    settings.value.networking.composeManagedSubnetPrefix = prefix;
    return {
      composeManagedSubnetPool: pool,
      composeManagedSubnetPrefix: prefix,
    };
  }

  async function loadAlertWebhookSetting() {
    const result = await apiRequest('/settings/alerts/webhook');
    const masked = String(result?.data?.webhook_url || '');
    const timeout = Number.isFinite(Number(result?.data?.webhook_timeout))
      ? Number(result.data.webhook_timeout)
      : 5;
    const enabledCategories = Array.isArray(result?.data?.enabled_categories)
      ? result.data.enabled_categories.map((item) => String(item || '').trim()).filter(Boolean)
      : [];
    const availableCategories = Array.isArray(result?.data?.available_categories)
      ? result.data.available_categories
      : [];
    settings.value.alerts.webhookUrl = '';
    settings.value.alerts.webhookUrlSet = !!result?.data?.webhook_url_set;
    settings.value.alerts.webhookUrlMasked = masked;
    settings.value.alerts.webhookTimeout = timeout;
    settings.value.alerts.enabledCategories = enabledCategories;
    settings.value.alerts.availableCategories = availableCategories;
    return {
      webhookUrl: '',
      webhookUrlSet: settings.value.alerts.webhookUrlSet,
      webhookUrlMasked: masked,
      webhookTimeout: timeout,
      enabledCategories,
      availableCategories,
    };
  }

  async function saveAlertWebhookSetting(webhookUrl, webhookTimeout, options = {}) {
    const value = String(webhookUrl || '').trim();
    const timeout = Number.isFinite(Number(webhookTimeout)) ? Number(webhookTimeout) : 5;
    const body = {
      webhook_timeout: timeout,
      enabled_categories: Array.isArray(options.enabledCategories)
        ? options.enabledCategories
        : settings.value.alerts.enabledCategories,
    };
    if (options.webhookUrlTouched) {
      body.webhook_url = value;
    }
    const result = await apiRequest('/settings/alerts/webhook', {
      method: 'PUT',
      body,
    });
    await loadAlertWebhookSetting();
    settings.value.alerts.webhookTimeout = timeout;
    return result;
  }

  async function loadAccessControlSetting() {
    const result = await apiRequest('/settings/access-control');
    const ips = Array.isArray(result?.data?.allowed_ips)
      ? result.data.allowed_ips.map((item) => String(item || '').trim()).filter(Boolean)
      : [];
    settings.value.accessControl.allowedIps = ips;
    settings.value.accessControl.enabled = ips.length > 0;
    return { allowedIps: ips, enabled: ips.length > 0 };
  }

  async function saveAccessControlSetting(allowedIpsText) {
    const ips = String(allowedIpsText || '')
      .split(/[\n,]+/)
      .map((item) => item.trim())
      .filter(Boolean);
    const result = await apiRequest('/settings/access-control', {
      method: 'PUT',
      body: { allowed_ips: ips },
    });
    await loadAccessControlSetting();
    return result;
  }

  async function sendAlertWebhookTest() {
    return apiRequest('/alerts/test', { method: 'POST', body: {} });
  }

  async function saveImageSourceSetting(imageSource, allowBuildImageReuse = true) {
    const value = String(imageSource || '').trim();
    const allowReuse = allowBuildImageReuse !== false;
    const result = await apiRequest('/settings/image-source', {
      method: 'PUT',
      body: {
        image_source: value,
        allow_build_image_reuse: allowReuse,
      },
    });
    settings.value.imageSource = value;
    settings.value.allowBuildImageReuse = allowReuse;
    return result;
  }

  async function saveNetworkingSetting(composeManagedSubnetPool, composeManagedSubnetPrefix) {
    const pool = String(composeManagedSubnetPool || '').trim();
    const prefix = Number(composeManagedSubnetPrefix);
    const result = await apiRequest('/settings/networking', {
      method: 'PUT',
      body: {
        compose_managed_subnet_pool: pool,
        compose_managed_subnet_prefix: prefix,
      },
    });
    settings.value.networking.composeManagedSubnetPool = pool;
    settings.value.networking.composeManagedSubnetPrefix = prefix;
    return result;
  }

  async function loadContainerLimitsSetting() {
    const result = await apiRequest('/settings/webui');
    const data = result?.data || {};
    settings.value.containerLimits.maxContainers = Number.isFinite(Number(data.max_containers)) ? Number(data.max_containers) : 30;
    settings.value.containerLimits.maxRenewTimes = Number.isFinite(Number(data.max_renew_times)) ? Number(data.max_renew_times) : 3;
    settings.value.webui.apiBase = String(data.api_base || '');
    settings.value.webui.pollIntervalSec = Number.isFinite(Number(data.poll_interval_sec)) ? Number(data.poll_interval_sec) : 30;
    return settings.value.containerLimits;
  }

  async function saveContainerLimitsSetting(maxContainers, maxRenewTimes) {
    const current = await apiRequest('/settings/webui');
    const apiBase = String(current?.data?.api_base || '').trim();
    const pollIntervalSec = Number.isFinite(Number(current?.data?.poll_interval_sec))
      ? Number(current.data.poll_interval_sec)
      : 30;

    const result = await apiRequest('/settings/webui', {
      method: 'PUT',
      body: {
        api_base: apiBase,
        poll_interval_sec: pollIntervalSec,
        max_containers: maxContainers,
        max_renew_times: maxRenewTimes,
      },
    });

    settings.value.containerLimits.maxContainers = Number(maxContainers);
    settings.value.containerLimits.maxRenewTimes = Number(maxRenewTimes);
    return result;
  }

  async function loadContainerDefaultsSetting() {
    const result = await apiRequest('/settings/container-defaults');
    const data = result?.data || {};
    settings.value.containerDefaults.maxTime = Number.isFinite(Number(data.max_time)) ? Number(data.max_time) : 3600;
    settings.value.containerDefaults.minPort = Number.isFinite(Number(data.min_port)) ? Number(data.min_port) : 20000;
    settings.value.containerDefaults.maxPort = Number.isFinite(Number(data.max_port)) ? Number(data.max_port) : 30000;
    settings.value.containerDefaults.memoryLimit = String(data.memory_limit || '512m');
    settings.value.containerDefaults.cpuLimit = data.cpu_limit == null ? null : Number(data.cpu_limit);
    settings.value.containerDefaults.cpuShares = Number.isFinite(Number(data.cpu_shares)) ? Number(data.cpu_shares) : 1024;
    return settings.value.containerDefaults;
  }

  async function saveContainerDefaultsSetting(payload) {
    const result = await apiRequest('/settings/container-defaults', { method: 'PUT', body: payload });
    const data = result?.data || {};
    settings.value.containerDefaults.maxTime = Number(data.max_time);
    settings.value.containerDefaults.minPort = Number(data.min_port);
    settings.value.containerDefaults.maxPort = Number(data.max_port);
    settings.value.containerDefaults.memoryLimit = String(data.memory_limit || '');
    settings.value.containerDefaults.cpuLimit = data.cpu_limit == null ? null : Number(data.cpu_limit);
    settings.value.containerDefaults.cpuShares = Number(data.cpu_shares);
    return result;
  }

  function applyTrafficCaptureData(data = {}) {
    settings.value.trafficCapture.enabled = !!data.enabled;
    settings.value.trafficCapture.defaultCapture = !!data.default_capture;
    settings.value.trafficCapture.retentionHours = Number.isFinite(Number(data.retention_hours))
      ? Number(data.retention_hours)
      : 168;
    settings.value.trafficCapture.quotaMb = Number.isFinite(Number(data.quota_mb))
      ? Number(data.quota_mb)
      : 1024;
    settings.value.trafficCapture.filter = String(data.filter || '');
    settings.value.trafficCapture.rotateMb = Number.isFinite(Number(data.rotate_mb))
      ? Number(data.rotate_mb)
      : 64;
    settings.value.trafficCapture.maxFiles = Number.isFinite(Number(data.max_files))
      ? Number(data.max_files)
      : 8;
    settings.value.trafficCapture.storageReady = !!data.storage_ready;
    return settings.value.trafficCapture;
  }

  async function loadTrafficCaptureSetting() {
    const result = await apiRequest('/settings/traffic-capture');
    return applyTrafficCaptureData(result?.data || {});
  }

  async function saveTrafficCaptureSetting(payload) {
    const result = await apiRequest('/settings/traffic-capture', { method: 'PUT', body: payload });
    applyTrafficCaptureData(result?.data || {});
    return result;
  }

  function applyComposePolicyData(data = {}) {
    settings.value.composePolicy.policy = String(data.policy || 'ctf');
    settings.value.composePolicy.unsupported = String(data.unsupported || 'warn');
    const waitSec = Number(data.dependency_wait_sec);
    settings.value.composePolicy.dependencyWaitSec = Number.isFinite(waitSec)
      ? waitSec
      : (settings.value.composePolicy.dependencyWaitSec ?? 20);
    return settings.value.composePolicy;
  }

  async function loadComposePolicySetting() {
    const result = await apiRequest('/settings/compose-policy');
    return applyComposePolicyData(result?.data || {});
  }

  async function saveComposePolicySetting(payload) {
    const result = await apiRequest('/settings/compose-policy', { method: 'PUT', body: payload });
    applyComposePolicyData(result?.data || {});
    return result;
  }

  async function loadSecurityLimitsSetting() {
    const result = await apiRequest('/settings/security-limits');
    const data = result?.data || {};
    settings.value.securityLimits.rateLimitPerMin = Number.isFinite(Number(data.rate_limit_per_min))
      ? Number(data.rate_limit_per_min)
      : 60;
    settings.value.securityLimits.authFailureLimitPerMin = Number.isFinite(Number(data.auth_failure_limit_per_min))
      ? Number(data.auth_failure_limit_per_min)
      : 10;
    settings.value.securityLimits.sessionTtlSec = Number.isFinite(Number(data.session_ttl_sec))
      ? Number(data.session_ttl_sec)
      : 86400;
    return settings.value.securityLimits;
  }

  async function saveSecurityLimitsSetting(payload) {
    const result = await apiRequest('/settings/security-limits', { method: 'PUT', body: payload });
    const data = result?.data || {};
    settings.value.securityLimits.rateLimitPerMin = Number(data.rate_limit_per_min);
    settings.value.securityLimits.authFailureLimitPerMin = Number(data.auth_failure_limit_per_min);
    settings.value.securityLimits.sessionTtlSec = Number(data.session_ttl_sec);
    return result;
  }

  async function exportSettings() {
    const result = await apiRequest('/settings/export');
    return result?.data || {};
  }

  async function importSettings(payload) {
    return apiRequest('/settings/import', { method: 'POST', body: payload });
  }

  return {
    settings,
    loadImageSourceSetting,
    loadNetworkingSetting,
    loadAlertWebhookSetting,
    saveAlertWebhookSetting,
    loadAccessControlSetting,
    saveAccessControlSetting,
    sendAlertWebhookTest,
    saveImageSourceSetting,
    saveNetworkingSetting,
    loadContainerLimitsSetting,
    saveContainerLimitsSetting,
    loadContainerDefaultsSetting,
    saveContainerDefaultsSetting,
    loadTrafficCaptureSetting,
    saveTrafficCaptureSetting,
    loadComposePolicySetting,
    saveComposePolicySetting,
    loadSecurityLimitsSetting,
    saveSecurityLimitsSetting,
    exportSettings,
    importSettings,
  };
});
