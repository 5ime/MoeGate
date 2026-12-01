import { computed, nextTick, ref } from 'vue';
import { storeToRefs } from 'pinia';
import { apiRequest, getApiBase, setApiBase } from '../api/client';
import { useAuthStore } from '../stores/authStore';
import { useUiStore } from '../stores/uiStore';
import { useConfirmAction } from './useConfirmAction';
import { DEFAULT_POLL_INTERVAL_MS, POLL_STORAGE_KEY } from './useTabNavigation';

function randomApiKey(bytes = 32) {
  const buf = new Uint8Array(bytes);
  crypto.getRandomValues(buf);
  let bin = '';
  buf.forEach((b) => { bin += String.fromCharCode(b); });
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

/** 摘掉 URL 中的 ticket / api_base，避免进历史与后续路由干扰 */
export function consumeLoginTicketFromLocation() {
  try {
    const url = new URL(window.location.href);
    const ticket = String(url.searchParams.get('ticket') || '').trim();
    const apiBase = String(url.searchParams.get('api_base') || url.searchParams.get('apibase') || '').trim();
    if (ticket || apiBase) {
      url.searchParams.delete('ticket');
      url.searchParams.delete('api_base');
      url.searchParams.delete('apibase');
      window.history.replaceState({}, document.title, `${url.pathname}${url.search}${url.hash}`);
    }
    return { ticket, apiBase, hasTicket: Boolean(ticket) };
  } catch {
    return { ticket: '', apiBase: '', hasTicket: false };
  }
}

export function useAppAuth({
  getPollIntervalMs,
  startAutoRefresh,
  stopAutoRefresh,
  runTabLoader,
  startInitialLoading,
  stopInitialLoading,
}) {
  const authStore = useAuthStore();
  const uiStore = useUiStore();
  const { activeTab } = storeToRefs(uiStore);

  const authApiKey = ref('');
  const authApiKeyVisible = ref(false);
  const authApiBase = ref('');
  const loginPending = ref(false);
  const loginOverlayRef = ref(null);
  const showSettings = ref(false);
  const settingsApiBase = ref('');
  const settingsPollSec = ref('');
  const settingsCurrentApiKey = ref('');
  const settingsNewApiKey = ref('');
  const changePasswordPending = ref(false);
  const runtimeApiBase = ref('');
  const runtimePollSec = ref('30');
  const { confirmModal, requestConfirm, onConfirm, onCancelConfirm } = useConfirmAction();

  const authStorageHint = computed(() => '登录成功后写入 HttpOnly Session，不会保存在 localStorage');
  const apiBaseDisplay = computed(() => runtimeApiBase.value || '当前站点');
  const pollDisplay = computed(() => `${runtimePollSec.value} 秒`);

  function clearPasswordFields() {
    settingsCurrentApiKey.value = '';
    settingsNewApiKey.value = '';
  }

  async function loadPersistedWebUiSettings() {
    const result = await apiRequest('/settings/webui');
    const persistedApiBase = String(result?.data?.api_base || '').trim();
    const persistedPollSec = Number.parseInt(String(result?.data?.poll_interval_sec || ''), 10);
    if (persistedApiBase) setApiBase(persistedApiBase);
    if (Number.isFinite(persistedPollSec) && persistedPollSec > 0) {
      localStorage.setItem(POLL_STORAGE_KEY, String(persistedPollSec * 1000));
    }
  }

  function syncRuntimeSettings() {
    const apiBase = getApiBase();
    runtimeApiBase.value = apiBase === window.location.origin ? '' : apiBase;
    runtimePollSec.value = String(Math.floor(getPollIntervalMs() / 1000));
  }

  function openSettings() {
    syncRuntimeSettings();
    settingsApiBase.value = runtimeApiBase.value;
    settingsPollSec.value = runtimePollSec.value;
    clearPasswordFields();
    showSettings.value = true;
  }

  function closeSettings() {
    showSettings.value = false;
    clearPasswordFields();
  }

  function fillSuggestedApiKey() {
    settingsNewApiKey.value = randomApiKey();
    uiStore.showMessage('已填入随机 API Key，保存设置时会二次确认', 'success');
  }

  async function persistWebUiAndOptionalKey({ rotateKey = false, current = '', next = '' } = {}) {
    changePasswordPending.value = true;
    try {
      const apiBaseText = String(settingsApiBase.value || '').trim();
      const secText = String(settingsPollSec.value || '').trim();
      let sec = Math.floor(DEFAULT_POLL_INTERVAL_MS / 1000);

      if (!secText) {
        localStorage.removeItem(POLL_STORAGE_KEY);
      } else {
        sec = Number.parseInt(secText, 10);
        if (!Number.isFinite(sec) || sec <= 0) throw new Error('自动刷新间隔需为正整数秒');
        localStorage.setItem(POLL_STORAGE_KEY, String(sec * 1000));
      }

      await apiRequest('/settings/webui', {
        method: 'PUT',
        body: { api_base: apiBaseText, poll_interval_sec: sec },
      });
      setApiBase(apiBaseText);
      syncRuntimeSettings();

      if (rotateKey) {
        await authStore.changePassword(current, next);
        closeSettings();
        stopAutoRefresh();
        uiStore.showMessage('设置已保存，API Key 已更新，请使用新密钥重新登录', 'success');
        return;
      }

      startAutoRefresh();
      closeSettings();
      uiStore.showMessage('设置已保存并持久化到服务端', 'success');
    } catch (error) {
      uiStore.showMessage(error.message || (rotateKey ? '保存或更新 API Key 失败' : '设置保存失败'), 'error');
    } finally {
      changePasswordPending.value = false;
    }
  }

  async function saveSettings() {
    const current = settingsCurrentApiKey.value.trim();
    const next = settingsNewApiKey.value.trim();
    const wantsKeyRotate = Boolean(current || next);

    if (wantsKeyRotate) {
      if (!current) return uiStore.showMessage('请输入当前 API Key', 'error');
      if (!next) return uiStore.showMessage('请输入新 API Key', 'error');
      requestConfirm(
        '确认更新 API Key',
        '更新后全部会话立即失效，需用新密钥重新登录。将同时保存 WebUI 设置。',
        () => persistWebUiAndOptionalKey({ rotateKey: true, current, next }),
        true,
      );
      return;
    }

    await persistWebUiAndOptionalKey();
  }

  async function finishLogin() {
    await loadPersistedWebUiSettings();
    syncRuntimeSettings();
    uiStore.showMessage('登录成功', 'success');
    await runTabLoader(activeTab.value, { force: true });
    startAutoRefresh();
  }

  async function onLogin() {
    const apiKey = authApiKey.value.trim();
    const apiBase = String(authApiBase.value || '').trim();
    if (!apiKey) {
      uiStore.showMessage('请输入 API Key', 'error');
      await nextTick();
      loginOverlayRef.value?.focusApiKey();
      return;
    }

    loginPending.value = true;
    const loadSeq = startInitialLoading();
    try {
      setApiBase(apiBase);
      syncRuntimeSettings();
      await authStore.login(apiKey);
      authApiKey.value = '';
      authApiKeyVisible.value = false;
      await finishLogin();
    } catch (error) {
      uiStore.showMessage(error.message || 'API Key 验证失败', 'error');
      await nextTick();
      loginOverlayRef.value?.focusApiKey();
    } finally {
      await stopInitialLoading(loadSeq);
      loginPending.value = false;
    }
  }

  async function tryAutoLoginFromQuery(preconsumed = null) {
    const { ticket, apiBase, hasTicket } = preconsumed || consumeLoginTicketFromLocation();
    if (!hasTicket && !apiBase) return false;

    if (apiBase) {
      try {
        setApiBase(apiBase);
        authApiBase.value = apiBase;
        syncRuntimeSettings();
      } catch (error) {
        uiStore.showMessage(error.message || 'API Base 无效', 'error');
        return false;
      }
    }
    if (!hasTicket) return false;

    loginPending.value = true;
    const loadSeq = startInitialLoading();
    try {
      await authStore.loginWithTicket(ticket);
      await finishLogin();
      return true;
    } catch (error) {
      uiStore.showMessage(error.message || '登录票无效或已过期', 'error');
      return false;
    } finally {
      await stopInitialLoading(loadSeq);
      loginPending.value = false;
    }
  }

  async function performLogout() {
    stopAutoRefresh();
    await authStore.logout();
    uiStore.showMessage('已退出登录', 'success');
  }

  function onLogout() {
    requestConfirm('退出登录', '确定退出登录？当前会话将被清除。', performLogout, true);
  }

  return {
    apiBaseDisplay,
    authApiBase,
    authApiKey,
    authApiKeyVisible,
    authStorageHint,
    changePasswordPending,
    closeSettings,
    confirmModal,
    fillSuggestedApiKey,
    loadPersistedWebUiSettings,
    loginOverlayRef,
    loginPending,
    onCancelConfirm,
    onConfirm,
    onLogin,
    onLogout,
    openSettings,
    pollDisplay,
    runtimeApiBase,
    runtimePollSec,
    saveSettings,
    settingsApiBase,
    settingsCurrentApiKey,
    settingsNewApiKey,
    settingsPollSec,
    showSettings,
    syncRuntimeSettings,
    peekAndClearLoginTicket: consumeLoginTicketFromLocation,
    tryAutoLoginFromQuery,
  };
}
