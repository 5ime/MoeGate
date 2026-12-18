<script setup>
import { computed } from 'vue';
import { storeToRefs } from 'pinia';
import { useNetworksStore } from '../../stores/networksStore';
import InfoTooltip from '../ui/InfoTooltip.vue';

const { networks } = storeToRefs(useNetworksStore());

const props = defineProps({
  form: { type: Object, required: true },
});

const isImage = computed(() => props.form.source === 'image');

const networkHelp = computed(() => (
  isImage.value
    ? '加入所选 Docker 网络；留空则使用默认 bridge'
    : 'Dockerfile 加入所选网络；Compose 忽略此项，由 Compose 自行管理'
));
</script>

<template>
  <div class="panel-card">
    <div class="panel-card-title">
      <svg class="h-[18px] w-[18px] flex-shrink-0 text-slate-500" viewBox="0 0 20 20" fill="currentColor"><path fill-rule="evenodd" d="M7.84 1.804A1 1 0 018.82 1h2.36a1 1 0 01.98.804l.331 1.652a6.993 6.993 0 011.929 1.115l1.598-.54a1 1 0 011.186.447l1.18 2.044a1 1 0 01-.205 1.251l-1.267 1.113a7.047 7.047 0 010 2.228l1.267 1.113a1 1 0 01.206 1.25l-1.18 2.045a1 1 0 01-1.187.447l-1.598-.54a6.993 6.993 0 01-1.929 1.115l-.33 1.652a1 1 0 01-.98.804H8.82a1 1 0 01-.98-.804l-.331-1.652a6.993 6.993 0 01-1.929-1.115l-1.598.54a1 1 0 01-1.186-.447l-1.18-2.044a1 1 0 01.205-1.251l1.267-1.114a7.05 7.05 0 010-2.227L1.821 7.773a1 1 0 01-.206-1.25l1.18-2.045a1 1 0 011.187-.447l1.598.54A6.993 6.993 0 017.51 3.456l.33-1.652zM10 13a3 3 0 100-6 3 3 0 000 6z" clip-rule="evenodd"/></svg>
      <span>基础参数</span>
      <span class="optional-badge">可选</span>
    </div>

    <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
      <div>
        <label for="containerUid" class="mb-2 field-label">
          用户标识 (UID)
          <InfoTooltip text="留空则自动生成 UUID" />
        </label>
        <input id="containerUid" v-model="props.form.uid" type="text" placeholder="可选" class="field-input" />
      </div>

      <div>
        <label for="maxTime" class="mb-2 field-label">
          存活时间 (秒)
          <InfoTooltip text="到期后自动销毁；留空则使用平台默认时长" />
        </label>
        <input id="maxTime" v-model="props.form.max_time" type="number" placeholder="3600" class="field-input" />
      </div>

      <div>
        <label for="containerCommand" class="mb-2 field-label">
          启动命令
          <InfoTooltip text="覆盖镜像默认入口；路径/Compose 模式通常留空" />
        </label>
        <input id="containerCommand" v-model="props.form.command" type="text" placeholder="可选" class="field-input" />
      </div>

      <div>
        <label for="containerTag" class="mb-2 field-label">
          构建标签
          <InfoTooltip v-if="!isImage" text="同名本地镜像可复用；关闭构建复用则强制重建" />
        </label>
        <div class="relative">
          <input
            id="containerTag"
            v-model="props.form.tag"
            :disabled="isImage"
            type="text"
            :placeholder="isImage ? '镜像模式下不可用' : '可选'"
            class="field-input"
          />
          <div
            v-if="isImage"
            class="absolute inset-0 flex items-center justify-center rounded-lg bg-slate-100/80 px-4 text-center text-xs font-medium leading-5 text-slate-600 backdrop-blur-sm"
          >
            镜像模式下不可用
          </div>
        </div>
      </div>

      <div class="md:col-span-2">
        <label for="containerNetworkSelect" class="mb-2 field-label">
          网络
          <InfoTooltip :text="networkHelp" />
        </label>
        <div class="relative">
          <select id="containerNetworkSelect" v-model="props.form.network" class="field-select">
            <option value="">默认 (bridge)</option>
            <option v-for="item in (networks.items || [])" :key="item.id || item.name" :value="item.name">{{ item.name }}</option>
          </select>
          <div class="field-select-chevron">
            <svg class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M5.23 7.21a.75.75 0 011.06.02L10 10.94l3.71-3.71a.75.75 0 111.06 1.06l-4.24 4.24a.75.75 0 01-1.06 0L5.21 8.29a.75.75 0 01.02-1.08z" clip-rule="evenodd" /></svg>
          </div>
        </div>
      </div>

      <div class="md:col-span-2">
        <label for="trafficCaptureSelect" class="mb-2 field-label">
          流量取证
          <InfoTooltip text="选择「录制」后会附带 tcpdump，将流量保存为 pcap" />
        </label>
        <div class="relative">
          <select id="trafficCaptureSelect" v-model="props.form.traffic_capture" class="field-select">
            <option value="">默认</option>
            <option value="on">录制</option>
            <option value="off">不录制</option>
          </select>
          <div class="field-select-chevron">
            <svg class="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M5.23 7.21a.75.75 0 011.06.02L10 10.94l3.71-3.71a.75.75 0 111.06 1.06l-4.24 4.24a.75.75 0 01-1.06 0L5.21 8.29a.75.75 0 01.02-1.08z" clip-rule="evenodd" /></svg>
          </div>
        </div>
      </div>

      <div v-if="!isImage && props.form.traffic_capture !== 'off'" class="md:col-span-2">
        <label for="trafficCaptureServices" class="mb-2 field-label">
          Compose 抓包 service
          <InfoTooltip text="仅 Compose 多 service 时有效；留空录全部，填写如 web,api 则只录列出的 service" />
        </label>
        <input
          id="trafficCaptureServices"
          v-model="props.form.traffic_capture_services"
          type="text"
          placeholder="留空=全部；例 web,api"
          class="field-input"
        />
      </div>
    </div>
  </div>
</template>
