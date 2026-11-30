import { computed, defineAsyncComponent, onMounted, onUnmounted, provide, watch } from 'vue';
import { storeToRefs } from 'pinia';
import TabSkeleton from '../components/ui/TabSkeleton.vue';
import { onUnauthorized } from '../api/client';
import { useAuthStore } from '../stores/authStore';
import { useContainersStore } from '../stores/containersStore';
import { useFrpStore } from '../stores/frpStore';
import { useImagesStore } from '../stores/imagesStore';
import { useNetworksStore } from '../stores/networksStore';
import { useSystemStore } from '../stores/systemStore';
import { useUiStore } from '../stores/uiStore';
import { useAppAuth } from './useAppAuth';
import { useInitialLoading } from './useInitialLoading';
import { usePreferencesModals } from './usePreferencesModals';
import { loadSettingsPanel } from './useSettingsTab';
import { useTabNavigation } from './useTabNavigation';

// 每个标签页独立成 chunk：首屏只加载容器页用到的代码，概况页的 uPlot 等
// 只在真正切过去时才下载。加载占位用骨架屏，避免切页时白屏跳动。
function lazyTab(loader) {
  return defineAsyncComponent({
    loader,
    loadingComponent: TabSkeleton,
    delay: 120,
    timeout: 20000,
    onError(error, retry, fail, attempts) {
      if (attempts <= 2) {
        retry();
        return;
      }
      fail(error);
    },
  });
}

const TABS = [
  { key: 'containers', label: '容器', desc: '容器与 Compose 管理' },
  { key: 'create', label: '创建', desc: '快速创建与高级参数' },
  { key: 'images', label: '镜像', desc: '受管镜像与拉取清理' },
  { key: 'networks', label: '网络', desc: '受管容器网络与占用状态' },
  { key: 'frp', label: 'FRP', desc: '内网穿透与健康检查' },
  { key: 'system', label: '概况', desc: '主机状态与资源监控' },
  { key: 'settings', label: '配置', desc: '运行配置、配额与安全' },
];

export function useAppShell() {
  const authStore = useAuthStore();
  const uiStore = useUiStore();
  const containersStore = useContainersStore();
  const imagesStore = useImagesStore();
  const networksStore = useNetworksStore();
  const frpStore = useFrpStore();
  const systemStore = useSystemStore();
  const { message, messageType } = storeToRefs(uiStore);
  const { containers, stats: containerStats } = storeToRefs(containersStore);

  const TAB_LOADERS = {
    containers: () => systemStore.refreshContainersPanel(),
    images: () => imagesStore.refreshImagesPanel(),
    networks: () => networksStore.refreshNetworksPanel(),
    create: async () => {},
    frp: () => frpStore.loadFrpPanel(),
    system: () => systemStore.loadSystemPanel(),
    settings: () => loadSettingsPanel(),
  };

  const TAB_COMPONENT_MAP = {
    containers: lazyTab(() => import('../components/tabs/ContainersTab.vue')),
    images: lazyTab(() => import('../components/tabs/ImagesTab.vue')),
    networks: lazyTab(() => import('../components/tabs/NetworksTab.vue')),
    create: lazyTab(() => import('../components/tabs/CreateTab.vue')),
    frp: lazyTab(() => import('../components/tabs/FrpTab.vue')),
    system: lazyTab(() => import('../components/tabs/SystemTab.vue')),
    settings: lazyTab(() => import('../components/tabs/SettingsTab.vue')),
  };

  const loggedIn = computed(() => authStore.isLoggedIn());

  const {
    activeTab,
    activeTabKey,
    tabNavEl,
    tabIndicatorAnimated,
    tabIndicatorStyle,
    tabTransitionName,
    normalizeTabKey,
    getPollIntervalMs,
    stopAutoRefresh,
    startAutoRefresh,
    runTabLoader,
    setTabEl,
    updateTabIndicator,
    onHashChange,
    updateHashForTab,
    switchTab,
  } = useTabNavigation({
    loggedIn,
    tabLoaders: TAB_LOADERS,
    tabs: TABS,
  });

  const { initialLoading, startInitialLoading, stopInitialLoading } = useInitialLoading();

  const auth = useAppAuth({
    getPollIntervalMs,
    startAutoRefresh,
    stopAutoRefresh,
    runTabLoader,
    startInitialLoading,
    stopInitialLoading,
  });

  const preferences = usePreferencesModals();

  const activeTabComponent = computed(
    () => TAB_COMPONENT_MAP[normalizeTabKey(activeTabKey.value)] || TAB_COMPONENT_MAP.containers,
  );

  const activeTabProps = computed(() => {
    if (activeTabKey.value === 'containers') {
      return {
        containers: containers.value,
        total: containerStats.value.total,
        running: containerStats.value.running,
      };
    }
    return {};
  });

  provide('switchTab', switchTab);
  provide('openImageSourcePreferences', preferences.openImageSourcePreferences);
  provide('openNetworkingPreferences', preferences.openNetworkingPreferences);
  provide('openSystemPreferences', preferences.openSystemPreferences);
  provide('signOutAllSessions', async () => {
    stopAutoRefresh();
    await authStore.logoutAll();
  });

  const serviceState = computed(() => {
    if (systemStore.statusError) {
      return { tone: 'error', label: '连接异常', title: systemStore.statusError };
    }
    if (!systemStore.lastUpdatedAt) {
      return { tone: 'idle', label: '等待连接', title: '正在获取服务状态' };
    }
    const docker = String(systemStore.systemStatus?.docker_version || '');
    if (!docker || docker === '不可用') {
      return { tone: 'warn', label: 'Docker 异常', title: 'Docker 守护进程不可达，容器操作会失败' };
    }
    return { tone: 'ok', label: '运行正常', title: '服务与 Docker 均可用' };
  });

  watch(
    activeTabKey,
    (tabKey) => {
      updateHashForTab(tabKey, { replace: !window.location.hash });
    },
  );

  watch(activeTabKey, async () => {
    updateTabIndicator();
  });

  const handleWindowResize = () => updateTabIndicator();

  onMounted(async () => {
    onUnauthorized(async () => {
      if (!loggedIn.value) return;
      stopAutoRefresh();
      await authStore.logout();
      uiStore.showMessage('登录已失效，请重新登录', 'warning');
    });

    window.addEventListener('resize', handleWindowResize);
    auth.syncRuntimeSettings();
    auth.authApiBase.value = auth.runtimeApiBase.value;
    const pendingTicketLogin = auth.peekAndClearLoginTicket();
    window.addEventListener('hashchange', onHashChange);
    // 首屏指示条先瞬时定位，避免从 left:0 过渡滑动
    updateTabIndicator({ animate: false });
    await authStore.restoreSession();
    if (!loggedIn.value) {
      await auth.tryAutoLoginFromQuery(pendingTicketLogin);
    }
    if (!loggedIn.value) return;
    const loadSeq = startInitialLoading();
    try {
      await auth.loadPersistedWebUiSettings();
    } catch (error) {
      uiStore.showMessage(error.message || '加载持久化设置失败，已使用本地设置', 'warning');
    }
    auth.syncRuntimeSettings();
    await runTabLoader(activeTabKey.value);
    startAutoRefresh();
    await stopInitialLoading(loadSeq);
    updateTabIndicator({ animate: false });
  });

  onUnmounted(() => {
    stopAutoRefresh();
    window.removeEventListener('hashchange', onHashChange);
    window.removeEventListener('resize', handleWindowResize);
  });

  return {
    currentYear: new Date().getFullYear(),
    tabs: TABS,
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
    ...auth,
    ...preferences,
  };
}
