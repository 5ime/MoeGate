import { ref } from 'vue';
import { defineStore } from 'pinia';
import {
  changeApiKeyPassword,
  checkSession,
  exchangeLoginTicket,
  issueLoginTicket,
  loginWithCookie,
  logoutAllSessions,
  logoutSession,
} from '../api/client';
import { useContainersStore } from './containersStore';
import { useFrpStore } from './frpStore';
import { useImagesStore } from './imagesStore';
import { useNetworksStore } from './networksStore';
import { useSystemStore } from './systemStore';
import { useUiStore } from './uiStore';

export const useAuthStore = defineStore('auth', () => {
  const sessionAuthenticated = ref(false);
  const sessionInfo = ref(null);

  function reset() {
    sessionAuthenticated.value = false;
    sessionInfo.value = null;
  }

  function isLoggedIn() {
    return sessionAuthenticated.value;
  }

  async function restoreSession() {
    try {
      const session = await checkSession();
      sessionInfo.value = session?.data || null;
      sessionAuthenticated.value = !!session?.data?.authenticated;
      return sessionAuthenticated.value;
    } catch {
      reset();
      return false;
    }
  }

  async function loadSessionInfo() {
    const session = await checkSession();
    sessionInfo.value = session?.data || null;
    sessionAuthenticated.value = !!sessionInfo.value?.authenticated;
    return sessionInfo.value;
  }

  async function login(apiKey) {
    const trimmed = String(apiKey || '').trim();
    if (!trimmed) {
      throw new Error('请输入 API Key');
    }

    await loginWithCookie(trimmed);
    sessionAuthenticated.value = true;
  }

  async function loginWithTicket(ticket) {
    const trimmed = String(ticket || '').trim();
    if (!trimmed) {
      throw new Error('缺少登录票');
    }
    await exchangeLoginTicket(trimmed);
    sessionAuthenticated.value = true;
  }

  async function createLoginTicket({ ttlSec, panelBase } = {}) {
    const result = await issueLoginTicket({ ttlSec, panelBase });
    return result?.data || null;
  }

  function resetSessionData() {
    reset();
    useContainersStore().reset();
    useImagesStore().reset();
    useNetworksStore().reset();
    useSystemStore().reset();
    useFrpStore().reset();
    useUiStore().reset();
  }

  async function logout() {
    // 先清本地会话，避免登出接口被认证封禁/网络异常时登录页出不来
    resetSessionData();
    useUiStore().closeDetailPanel();
    try {
      await logoutSession();
    } catch {
      // ignore network errors during logout
    }
  }

  async function logoutAll() {
    const result = await logoutAllSessions();
    resetSessionData();
    useUiStore().closeDetailPanel();
    return result;
  }

  async function changePassword(currentApiKey, newApiKey) {
    const current = String(currentApiKey || '').trim();
    const next = String(newApiKey || '').trim();
    if (!current) throw new Error('请输入当前 API Key');
    if (!next) throw new Error('请输入新 API Key');
    if (next.length < 16) throw new Error('新 API Key 长度至少 16 字符');
    await changeApiKeyPassword({ currentApiKey: current, newApiKey: next });
    resetSessionData();
    useUiStore().closeDetailPanel();
  }

  return {
    sessionAuthenticated,
    sessionInfo,
    reset,
    isLoggedIn,
    restoreSession,
    loadSessionInfo,
    login,
    loginWithTicket,
    createLoginTicket,
    logout,
    logoutAll,
    changePassword,
  };
});
