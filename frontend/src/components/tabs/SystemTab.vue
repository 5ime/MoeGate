<script setup>
import { computed, ref } from 'vue';
import { storeToRefs } from 'pinia';
import { useSystemStore } from '../../stores/systemStore';
import { useUiStore } from '../../stores/uiStore';
import { formatRelativeTime } from '../../utils/format';
import TrendChart from '../charts/TrendChart.vue';
import StatCard from '../ui/StatCard.vue';
import SectionCard from '../ui/SectionCard.vue';

const systemStore = useSystemStore();
const uiStore = useUiStore();
const { systemStatus, metricsText, trend, statusError, lastUpdatedAt } = storeToRefs(systemStore);

const refreshing = ref(false);

const updatedAtText = computed(() => formatRelativeTime(lastUpdatedAt.value));

async function refresh() {
  try {
    refreshing.value = true;
    await systemStore.loadSystemPanel();
  } catch (error) {
    uiStore.showMessage(error.message || '概况面板加载失败', 'error');
  } finally {
    refreshing.value = false;
  }
}

async function copyMetrics() {
  const text = metricsText.value || '';
  if (!text) {
    uiStore.showMessage('暂无可复制的指标', 'warning');
    return;
  }
  try {
    await navigator.clipboard.writeText(text);
    uiStore.showMessage('指标已复制到剪贴板', 'success');
  } catch {
    uiStore.showMessage('复制失败，请手动选择文本', 'error');
  }
}
</script>

<template>
  <section class="space-y-5">
    <div class="rounded-xl border border-slate-200 p-5 md:p-6">
      <div class="mb-4 flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 pb-4">
        <div>
          <p class="text-[12px] font-medium uppercase tracking-wider text-slate-500">主机概况</p>
          <h2 class="mt-1 text-[24px] font-semibold leading-tight tracking-tight text-slate-900">状态总览</h2>
        </div>
        <div class="flex items-center gap-2">
          <span class="hidden text-[11px] text-slate-500 sm:inline">{{ updatedAtText }}</span>
          <button
            id="refreshSystemBtn"
            class="inline-flex h-8 items-center justify-center gap-1.5 rounded-[10px] border border-slate-900 bg-slate-900 px-3 text-xs font-medium text-white transition hover:border-slate-700 hover:bg-slate-700 active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
            :disabled="refreshing"
            @click="refresh"
          >{{ refreshing ? '刷新中...' : '刷新概况' }}</button>
        </div>
      </div>

      <div class="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div class="xl:col-span-12">
          <div class="grid grid-cols-1 gap-3 md:grid-cols-3">
            <!-- 第 1 行 -->
            <SectionCard class="h-[90px] flex flex-col justify-between px-4 py-3">
              <div class="text-[11px] font-medium uppercase tracking-[0.16em] text-slate-500">当前负载</div>
              <div class="mt-1 flex items-baseline gap-2">
                <span id="sysCpuUsageNow" class="mt-1 block text-[26px] font-semibold leading-none tracking-tight text-slate-900">{{ systemStatus?.cpu_usage ?? '-' }}</span>
                <span class="text-xs font-medium text-slate-500">CPU</span>
                <span class="text-slate-300">/</span>
                <span id="sysMemoryUsageNow" class="mt-1 block text-[26px] font-semibold leading-none tracking-tight text-slate-900">{{ systemStatus?.memory_usage ?? '-' }}</span>
                <span class="text-xs font-medium text-slate-500">内存</span>
              </div>
            </SectionCard>
            <StatCard title="CPU 核心" :value="systemStatus?.cpu_cores ?? '-'" value-id="sysCpuCores" />
            <StatCard title="内存总量" :value="systemStatus?.memory_total || '-'" value-id="sysMemoryTotal" />

            <!-- 第 2 行 -->
            <SectionCard class="h-[90px] flex flex-col justify-between px-4 py-3">
              <div class="text-[11px] font-medium uppercase tracking-[0.16em] text-slate-500">磁盘容量</div>
              <div class="mt-1 flex items-baseline gap-2">
                <span id="sysDiskUsage" class="block text-[26px] font-semibold leading-none tracking-tight text-slate-900">
                  {{ systemStatus?.disk_usage || '-' }}
                </span>
                <span class="text-slate-300">/</span>
                <span id="sysDiskMeta" class="text-xs font-medium text-slate-500">
                  <span v-if="systemStatus?.disk_used && systemStatus?.disk_total">
                    {{ systemStatus?.disk_used }}/{{ systemStatus?.disk_total }}
                  </span>
                  <span v-else>-</span>
                </span>
              </div>
            </SectionCard>
            <StatCard title="系统类型" :value="systemStatus?.system || '-'" value-id="sysSystem" />
            <StatCard title="Docker 版本" :value="systemStatus?.docker_version || '-'" value-id="sysDockerVersion" />
          </div>

          <div class="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
            <StatCard
              title="受管容器"
              :value="systemStatus?.containers_running ?? '-'"
              suffix="运行"
              :secondary-value="systemStatus?.containers_total ?? '-'"
              secondary-suffix="总数"
            />
            <StatCard title="独立容器" :value="systemStatus?.standalone_containers ?? '-'" />
            <StatCard title="Compose 容器" :value="systemStatus?.compose_containers ?? '-'" />
          </div>

          <div v-if="statusError" class="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-[13px] text-rose-800">
            服务状态读取失败：{{ statusError }}
          </div>
        </div>
      </div>
    </div>

    <div class="rounded-xl border border-slate-200 p-5 md:p-6">
        <div class="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
          <h3 class="text-base font-semibold tracking-tight text-slate-900">资源趋势</h3>
          <span class="text-[13px] text-slate-500">最近 20 次采样</span>
        </div>
        <div class="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <TrendChart
            chart-id="cpuTrend"
            meta-id="cpuTrendMeta"
            title="CPU 趋势"
            color="#334155"
            card-class="rounded-xl border border-slate-200 bg-white p-4"
            :threshold="80"
            :values="trend.cpu"
            :timestamps="trend.ts"
          />
          <TrendChart
            chart-id="memTrend"
            meta-id="memTrendMeta"
            title="内存趋势"
            color="#475569"
            card-class="rounded-xl border border-slate-200 bg-white p-4"
            :threshold="85"
            :values="trend.mem"
            :timestamps="trend.ts"
          />
        </div>
    </div>

    <div class="rounded-xl border border-slate-200 p-5 md:p-6">
      <div class="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <h3 class="text-base font-semibold tracking-tight text-slate-900">Metrics</h3>
        <div class="flex items-center gap-2">
          <span class="text-[13px] text-slate-500">Prometheus 文本</span>
          <button
            type="button"
            class="inline-flex h-8 items-center justify-center rounded-[10px] border border-slate-200 bg-white px-3 text-xs font-medium text-slate-900 transition hover:border-[#d2d5dc] hover:bg-[#fbfbfc] active:translate-y-[0.5px] disabled:cursor-not-allowed disabled:opacity-55"
            @click="copyMetrics"
          >复制</button>
        </div>
      </div>
      <pre class="mt-1.5 max-h-[430px] overflow-auto rounded-xl border border-slate-200 bg-[#fbfbfc] p-3 font-mono text-xs leading-relaxed text-slate-900">{{ metricsText || '# 暂无指标' }}</pre>
    </div>
  </section>
</template>
