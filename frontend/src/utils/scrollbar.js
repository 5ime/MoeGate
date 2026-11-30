import { ClickScrollPlugin, OverlayScrollbars } from 'overlayscrollbars';

let pluginsRegistered = false;

export function ensureScrollbarPlugins() {
  if (pluginsRegistered) return;
  OverlayScrollbars.plugin(ClickScrollPlugin);
  pluginsRegistered = true;
}

/** 全局默认：浅色细条、滚动时显示、点击轨道可跳转 */
export const defaultScrollbarOptions = {
  overflow: {
    x: 'scroll',
    y: 'scroll',
  },
  scrollbars: {
    theme: 'os-theme-moegate',
    visibility: 'auto',
    autoHide: 'leave',
    autoHideDelay: 600,
    dragScroll: true,
    clickScroll: true,
  },
};

export function createScrollbarOptions(overrides = {}) {
  const base = defaultScrollbarOptions;
  return {
    ...base,
    ...overrides,
    overflow: {
      ...base.overflow,
      ...(overrides.overflow || {}),
    },
    scrollbars: {
      ...base.scrollbars,
      ...(overrides.scrollbars || {}),
    },
  };
}
