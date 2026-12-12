import { ref } from 'vue';
import { storeToRefs } from 'pinia';
import { useSettingsStore } from '../stores/settingsStore';
import { useSystemStore } from '../stores/systemStore';
import { useUiStore } from '../stores/uiStore';
import {
  createRegistry,
  deleteRegistry,
  updateRegistry,
  useRegistriesStore,
} from '../stores/registriesStore';
import { useConfirmAction } from './useConfirmAction';

export function usePreferencesModals() {
  const settingsStore = useSettingsStore();
  const systemStore = useSystemStore();
  const uiStore = useUiStore();
  const registriesStore = useRegistriesStore();
  const { activeTab } = storeToRefs(uiStore);
  const { registries } = storeToRefs(registriesStore);
  const {
    confirmModal: registryConfirmModal,
    requestConfirm: requestRegistryConfirm,
    onConfirm: onRegistryConfirm,
    onCancelConfirm: onRegistryCancelConfirm,
  } = useConfirmAction();

  const showImageSourcePreferences = ref(false);
  const showNetworkingPreferences = ref(false);
  const showSystemPreferences = ref(false);
  const showRegistryForm = ref(false);
  const imageSourcePreferencesLoading = ref(false);
  const imageSourcePreferencesSaving = ref(false);
  const networkingPreferencesLoading = ref(false);
  const networkingPreferencesSaving = ref(false);
  const systemPreferencesLoading = ref(false);
  const systemPreferencesSaving = ref(false);
  const systemTestSending = ref(false);
  const registriesLoading = ref(false);
  const registryFormSaving = ref(false);
  const registryEditingId = ref('');
  const imageSourceInput = ref('');
  const allowBuildImageReuseInput = ref(true);
  const composeManagedSubnetPool = ref('172.30.0.0/16');
  const composeManagedSubnetPrefix = ref('24');
  const webhookUrl = ref('');
  const webhookUrlSet = ref(false);
  const webhookUrlMasked = ref('');
  const webhookUrlTouched = ref(false);
  const webhookTimeout = ref('5');
  const alertEnabledCategories = ref([]);
  const alertAvailableCategories = ref([]);
  const allowedIpsText = ref('');
  const registryForm = ref({
    address: '',
    name: '',
    username: '',
    password: '',
    namespace: '',
    remark: '',
  });

  async function openSystemPreferences() {
    if (systemPreferencesLoading.value) return;

    systemPreferencesLoading.value = true;
    try {
      const [webhook, accessControl] = await Promise.all([
        settingsStore.loadAlertWebhookSetting(),
        settingsStore.loadAccessControlSetting(),
      ]);
      webhookUrl.value = String(webhook?.webhookUrl || '');
      webhookUrlSet.value = !!webhook?.webhookUrlSet;
      webhookUrlMasked.value = String(webhook?.webhookUrlMasked || '');
      webhookUrlTouched.value = false;
      webhookTimeout.value = String(webhook?.webhookTimeout ?? 5);
      alertEnabledCategories.value = Array.isArray(webhook?.enabledCategories)
        ? [...webhook.enabledCategories]
        : [];
      alertAvailableCategories.value = Array.isArray(webhook?.availableCategories)
        ? webhook.availableCategories
        : [];
      allowedIpsText.value = Array.isArray(accessControl?.allowedIps)
        ? accessControl.allowedIps.join('\n')
        : '';
      showSystemPreferences.value = true;
    } catch (error) {
      uiStore.showMessage(error.message || '加载系统偏好失败', 'error');
    } finally {
      systemPreferencesLoading.value = false;
    }
  }

  function closeSystemPreferences() {
    showSystemPreferences.value = false;
  }

  async function saveSystemPreferences() {
    systemPreferencesSaving.value = true;
    try {
      const [webhookResult, accessResult] = await Promise.all([
        settingsStore.saveAlertWebhookSetting(webhookUrl.value, webhookTimeout.value, {
          webhookUrlTouched: webhookUrlTouched.value,
          enabledCategories: alertEnabledCategories.value,
        }),
        settingsStore.saveAccessControlSetting(allowedIpsText.value),
      ]);
      const msg = String(accessResult?.msg || webhookResult?.msg || '系统偏好已保存');
      uiStore.showMessage(msg, 'success');
      closeSystemPreferences();
      if (activeTab.value === 'system') {
        await systemStore.loadSystemPanel().catch(() => {});
      }
    } catch (error) {
      uiStore.showMessage(error.message || '保存系统偏好失败', 'error');
    } finally {
      systemPreferencesSaving.value = false;
    }
  }

  async function sendSystemWebhookTest() {
    systemTestSending.value = true;
    try {
      const result = await settingsStore.sendAlertWebhookTest();
      uiStore.showMessage(String(result?.msg || '测试消息已发送'), 'success');
    } catch (error) {
      uiStore.showMessage(error.message || '发送测试消息失败', 'error');
    } finally {
      systemTestSending.value = false;
    }
  }

  function resetRegistryForm() {
    registryEditingId.value = '';
    registryForm.value = {
      address: '',
      name: '',
      username: '',
      password: '',
      namespace: '',
      remark: '',
    };
  }

  async function refreshRegistries() {
    registriesLoading.value = true;
    try {
      await registriesStore.loadRegistries();
    } finally {
      registriesLoading.value = false;
    }
  }

  async function openImageSourcePreferences() {
    if (imageSourcePreferencesLoading.value) return;

    imageSourcePreferencesLoading.value = true;
    try {
      const [imageSettings] = await Promise.all([
        settingsStore.loadImageSourceSetting(),
        refreshRegistries(),
      ]);
      imageSourceInput.value = String(imageSettings?.imageSource || '');
      allowBuildImageReuseInput.value = imageSettings?.allowBuildImageReuse !== false;
      showImageSourcePreferences.value = true;
    } catch (error) {
      uiStore.showMessage(error.message || '加载镜像源设置失败', 'error');
    } finally {
      imageSourcePreferencesLoading.value = false;
    }
  }

  function closeImageSourcePreferences() {
    showImageSourcePreferences.value = false;
    closeRegistryForm();
  }

  async function saveImageSourcePreferences() {
    imageSourcePreferencesSaving.value = true;
    try {
      const result = await settingsStore.saveImageSourceSetting(
        imageSourceInput.value,
        allowBuildImageReuseInput.value,
      );
      imageSourceInput.value = settingsStore.settings.imageSource;
      allowBuildImageReuseInput.value = settingsStore.settings.allowBuildImageReuse !== false;
      uiStore.showMessage(String(result?.msg || '镜像源设置已保存'), 'success');
      closeImageSourcePreferences();
    } catch (error) {
      uiStore.showMessage(error.message || '保存镜像源设置失败', 'error');
    } finally {
      imageSourcePreferencesSaving.value = false;
    }
  }

  function openAddRegistry() {
    resetRegistryForm();
    showRegistryForm.value = true;
  }

  function openEditRegistry(item) {
    registryEditingId.value = String(item?.id || '');
    registryForm.value = {
      address: String(item?.address || ''),
      name: String(item?.name || ''),
      username: String(item?.username || ''),
      password: '',
      namespace: String(item?.namespace || ''),
      remark: String(item?.remark || ''),
    };
    showRegistryForm.value = true;
  }

  function closeRegistryForm() {
    showRegistryForm.value = false;
    resetRegistryForm();
  }

  async function saveRegistryForm() {
    const payload = {
      address: String(registryForm.value.address || '').trim(),
      name: String(registryForm.value.name || '').trim(),
      username: String(registryForm.value.username || '').trim(),
      namespace: String(registryForm.value.namespace || '').trim(),
      remark: String(registryForm.value.remark || '').trim(),
    };
    if (!payload.address) {
      uiStore.showMessage('仓库地址不能为空', 'error');
      return;
    }

    const password = String(registryForm.value.password || '');
    if (password) {
      payload.password = password;
    }

    registryFormSaving.value = true;
    try {
      if (registryEditingId.value) {
        await updateRegistry(registryEditingId.value, payload);
        uiStore.showMessage('仓库已更新', 'success');
      } else {
        await createRegistry(payload);
        uiStore.showMessage('仓库已添加', 'success');
      }
      closeRegistryForm();
      await refreshRegistries();
    } catch (error) {
      uiStore.showMessage(error.message || '保存仓库失败', 'error');
    } finally {
      registryFormSaving.value = false;
    }
  }

  function confirmDeleteRegistry(item) {
    const title = item?.name || item?.address || item?.id || '该仓库';
    requestRegistryConfirm(
      '删除仓库',
      `确定删除仓库「${title}」吗？删除后拉取对应镜像将不再自动鉴权。`,
      async () => {
        try {
          await deleteRegistry(item.id);
          uiStore.showMessage('仓库已删除', 'success');
          await refreshRegistries();
        } catch (error) {
          uiStore.showMessage(error.message || '删除仓库失败', 'error');
        }
      },
      true,
    );
  }

  function useRegistryAsPrefix(item) {
    const prefix = String(item?.image_prefix || item?.address || '').trim();
    if (!prefix) {
      uiStore.showMessage('该仓库没有可用前缀', 'warning');
      return;
    }
    imageSourceInput.value = prefix;
    uiStore.showMessage(`已填入前缀：${prefix}`, 'info');
  }

  async function openNetworkingPreferences() {
    if (networkingPreferencesLoading.value) return;

    networkingPreferencesLoading.value = true;
    try {
      const networking = await settingsStore.loadNetworkingSetting();
      composeManagedSubnetPool.value = String(
        networking?.composeManagedSubnetPool
        || settingsStore.settings.networking.composeManagedSubnetPool
        || '172.30.0.0/16',
      );
      composeManagedSubnetPrefix.value = String(
        networking?.composeManagedSubnetPrefix
        ?? settingsStore.settings.networking.composeManagedSubnetPrefix
        ?? 24,
      );
      showNetworkingPreferences.value = true;
    } catch (error) {
      uiStore.showMessage(error.message || '加载 Compose 网络池设置失败', 'error');
    } finally {
      networkingPreferencesLoading.value = false;
    }
  }

  function closeNetworkingPreferences() {
    showNetworkingPreferences.value = false;
  }

  async function saveNetworkingPreferences() {
    networkingPreferencesSaving.value = true;
    try {
      const result = await settingsStore.saveNetworkingSetting(
        composeManagedSubnetPool.value,
        composeManagedSubnetPrefix.value,
      );
      composeManagedSubnetPool.value = String(
        settingsStore.settings.networking.composeManagedSubnetPool || '172.30.0.0/16',
      );
      composeManagedSubnetPrefix.value = String(
        settingsStore.settings.networking.composeManagedSubnetPrefix ?? 24,
      );
      uiStore.showMessage(String(result?.msg || 'Compose 网络池设置已保存'), 'success');
      closeNetworkingPreferences();
    } catch (error) {
      uiStore.showMessage(error.message || '保存 Compose 网络池设置失败', 'error');
    } finally {
      networkingPreferencesSaving.value = false;
    }
  }

  return {
    showImageSourcePreferences,
    showNetworkingPreferences,
    showSystemPreferences,
    showRegistryForm,
    imageSourcePreferencesLoading,
    imageSourcePreferencesSaving,
    networkingPreferencesLoading,
    networkingPreferencesSaving,
    systemPreferencesLoading,
    systemPreferencesSaving,
    systemTestSending,
    registriesLoading,
    registryFormSaving,
    registryEditingId,
    registries,
    registryForm,
    registryConfirmModal,
    imageSourceInput,
    allowBuildImageReuseInput,
    composeManagedSubnetPool,
    composeManagedSubnetPrefix,
    webhookUrl,
    webhookUrlSet,
    webhookUrlMasked,
    webhookUrlTouched,
    webhookTimeout,
    alertEnabledCategories,
    alertAvailableCategories,
    allowedIpsText,
    openSystemPreferences,
    closeSystemPreferences,
    saveSystemPreferences,
    sendSystemWebhookTest,
    openImageSourcePreferences,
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
    openNetworkingPreferences,
    closeNetworkingPreferences,
    saveNetworkingPreferences,
  };
}
