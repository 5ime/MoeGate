import { computed, nextTick, ref } from 'vue';
import { storeToRefs } from 'pinia';
import { useUiStore } from '../stores/uiStore';

export const DEFAULT_POLL_INTERVAL_MS = 30000;
export const POLL_STORAGE_KEY = 'pollIntervalMs';
export const DEFAULT_TAB_KEY = 'containers';

export function useTabNavigation({
  loggedIn,
  tabLoaders,
  tabs,
}) {
  const uiStore = useUiStore();
  const { activeTab } = storeToRefs(uiStore);
  const validTabKeys = new Set(tabs.map((tab) => tab.key));
  let pollTimerId = null;

  const tabNavEl = ref(null);
  const tabEls = ref({});
  const tabDirection = ref(1);
  // 首次定位指示条时关掉过渡，避免刷新后从第一个 tab 滑过来
  const tabIndicatorAnimated = ref(false);
  const tabIndicatorStyle = ref({
    opacity: 0,
    left: '0px',
    width: '0px',
    height: '38px',
  });

  const activeTabMeta = computed(() => tabs.find((tab) => tab.key === activeTab.value) || tabs[0]);
  const tabTransitionName = computed(() => (
    tabDirection.value >= 0 ? 'tab-page-forward' : 'tab-page-back'
  ));

  function tabIndexOf(tabKey) {
    const index = tabs.findIndex((tab) => tab.key === tabKey);
    return index >= 0 ? index : 0;
  }

  function normalizeTabKey(tabKey) {
    return validTabKeys.has(tabKey) ? tabKey : DEFAULT_TAB_KEY;
  }

  function getTabFromHash() {
    return normalizeTabKey(window.location.hash.replace(/^#/, ''));
  }

  function updateHashForTab(tabKey, { replace = false } = {}) {
    const nextHash = `#${normalizeTabKey(tabKey)}`;
    if (window.location.hash === nextHash) return;
    if (replace) {
      const nextUrl = `${window.location.pathname}${window.location.search}${nextHash}`;
      window.history.replaceState(null, '', nextUrl);
      return;
    }
    window.location.hash = nextHash;
  }

  function getPollIntervalMs() {
    const raw = Number.parseInt(localStorage.getItem(POLL_STORAGE_KEY) || `${DEFAULT_POLL_INTERVAL_MS}`, 10);
    if (!Number.isFinite(raw) || raw <= 0) return DEFAULT_POLL_INTERVAL_MS;
    return raw;
  }

  function stopAutoRefresh() {
    if (pollTimerId !== null) {
      window.clearInterval(pollTimerId);
      pollTimerId = null;
    }
  }

  function startAutoRefresh() {
    stopAutoRefresh();
    if (!loggedIn.value) return;
    pollTimerId = window.setInterval(() => {
      refreshActiveTab();
    }, getPollIntervalMs());
  }

  async function runTabLoader(tabKey) {
    if (!loggedIn.value) return;
    const loader = tabLoaders[normalizeTabKey(tabKey)] || tabLoaders[DEFAULT_TAB_KEY];
    try {
      await loader();
    } catch (error) {
      uiStore.showMessage(error.message || '标签页加载失败', 'error');
    }
  }

  async function activateTab(tabKey, { syncHash = true } = {}) {
    const nextTabKey = normalizeTabKey(tabKey);
    const prevIndex = tabIndexOf(activeTab.value);
    const nextIndex = tabIndexOf(nextTabKey);
    if (nextTabKey !== activeTab.value) {
      tabDirection.value = nextIndex >= prevIndex ? 1 : -1;
    }
    uiStore.setActiveTab(nextTabKey);
    if (syncHash) updateHashForTab(nextTabKey);
    updateTabIndicator({ scrollIntoView: true });
    if (typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
    await runTabLoader(nextTabKey);
  }

  async function switchTab(tabKey) {
    await activateTab(tabKey);
  }

  function setTabEl(key, el) {
    if (!key) return;
    if (el) tabEls.value[key] = el;
  }

  function updateTabIndicator({ scrollIntoView = false, animate = tabIndicatorAnimated.value } = {}) {
    nextTick(() => {
      const nav = tabNavEl.value;
      const el = tabEls.value?.[activeTab.value];
      if (!nav || !el) return;

      const width = el.offsetWidth;
      const height = el.offsetHeight;
      if (!Number.isFinite(width) || width <= 0) return;

      if (!animate) {
        tabIndicatorAnimated.value = false;
      }

      tabIndicatorStyle.value = {
        opacity: 1,
        left: `${el.offsetLeft}px`,
        width: `${width}px`,
        height: `${height}px`,
      };

      if (!animate) {
        // 等布局样式落地后再开过渡，后续用户切 tab 才有滑动效果
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            tabIndicatorAnimated.value = true;
          });
        });
      }

      if (scrollIntoView && typeof el.scrollIntoView === 'function') {
        el.scrollIntoView({
          behavior: animate ? 'smooth' : 'auto',
          inline: 'nearest',
          block: 'nearest',
        });
      }
    });
  }

  async function refreshActiveTab() {
    await runTabLoader(activeTab.value);
  }

  async function onHashChange() {
    const nextTabKey = getTabFromHash();
    if (nextTabKey === activeTab.value) return;
    await activateTab(nextTabKey, { syncHash: false });
  }

  function initTabFromHash() {
    uiStore.setActiveTab(getTabFromHash());
    updateHashForTab(activeTab.value, {
      replace:
        !window.location.hash
        || normalizeTabKey(window.location.hash.replace(/^#/, '')) !== window.location.hash.replace(/^#/, ''),
    });
  }

  // 在首次渲染前同步 hash，避免默认 containers → 目标 tab 触发页面过渡顿挫
  if (typeof window !== 'undefined') {
    initTabFromHash();
  }

  return {
    activeTab: activeTabMeta,
    activeTabKey: activeTab,
    tabNavEl,
    tabEls,
    tabDirection,
    tabTransitionName,
    tabIndicatorAnimated,
    tabIndicatorStyle,
    normalizeTabKey,
    getTabFromHash,
    updateHashForTab,
    getPollIntervalMs,
    stopAutoRefresh,
    startAutoRefresh,
    runTabLoader,
    activateTab,
    switchTab,
    setTabEl,
    updateTabIndicator,
    refreshActiveTab,
    onHashChange,
    initTabFromHash,
  };
}
