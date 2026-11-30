/** 纯格式化工具：不依赖 Vue/DOM，便于 Node 原生测试。 */

export function formatUptime(totalSeconds) {
  const seconds = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  if (!seconds) return '-';
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days) return `${days} 天 ${hours} 小时`;
  if (hours) return `${hours} 小时 ${minutes} 分`;
  if (minutes) return `${minutes} 分`;
  return `${seconds} 秒`;
}

export function formatRelativeTime(timestamp, now = Date.now()) {
  const value = Number(timestamp) || 0;
  if (!value) return '尚未刷新';
  const diff = Math.max(0, Math.round((now - value) / 1000));
  if (diff < 5) return '刚刚更新';
  if (diff < 60) return `${diff} 秒前更新`;
  if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前更新`;
  return `${Math.floor(diff / 3600)} 小时前更新`;
}

export function formatContainerId(id) {
  const value = String(id || '').trim();
  if (!value) return '-';
  if (value.length <= 28) return value;
  return `${value.slice(0, 12)}...${value.slice(-12)}`;
}

const BYTE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB'];

export function formatBytes(bytes) {
  const value = Number(bytes);
  if (!Number.isFinite(value) || value <= 0) return '0 B';
  let size = value;
  let unitIndex = 0;
  while (size >= 1024 && unitIndex < BYTE_UNITS.length - 1) {
    size /= 1024;
    unitIndex += 1;
  }
  const digits = size >= 100 || unitIndex === 0 ? 0 : 1;
  return `${size.toFixed(digits)} ${BYTE_UNITS[unitIndex]}`;
}

/** 把 /containers/<id>/stats 的原始数值转成详情面板可读字段。 */
export function buildRuntimeFields(stats) {
  if (!stats || stats.running !== true) return null;
  return {
    cpu_percent: `${Number(stats.cpu_percent || 0).toFixed(2)}%`,
    memory_percent: `${Number(stats.memory_percent || 0).toFixed(1)}%`,
    memory_usage: `${formatBytes(stats.memory_usage)} / ${formatBytes(stats.memory_limit)}`,
    network_io: `↓ ${formatBytes(stats.network_rx)} · ↑ ${formatBytes(stats.network_tx)}`,
    block_io: `读 ${formatBytes(stats.block_read)} · 写 ${formatBytes(stats.block_write)}`,
    pids: Number(stats.pids || 0),
  };
}
