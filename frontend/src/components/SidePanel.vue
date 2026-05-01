<template>
  <div class="side-panel" :class="{ collapsed }">
    <div class="panel-header" @click="collapsed = !collapsed">
      <span class="panel-header-title" v-show="!collapsed">MappingWisdom</span>
      <span class="panel-toggle-icon">{{ collapsed ? '▶' : '◀' }}</span>
    </div>
    <div class="panel-body" v-show="!collapsed">
      <el-tabs v-model="activeTab" class="panel-tabs">
        <el-tab-pane label="人员" name="personnel">
          <div class="tab-header">
            <span class="tab-title">野外作业人员</span>
            <span class="tab-count">{{ personnelList.length }}</span>
          </div>
          <div class="items-list">
            <div
              v-for="p in personnelList"
              :key="p.id"
              class="person-item"
              :class="{ checked: p.is_checked_in }"
              @click="$emit('flyToPersonnel', p)"
            >
              <div class="item-avatar" :style="{ background: p.is_checked_in ? avatarColor(p.name) : '#909399' }">
                {{ p.name.charAt(0) }}
              </div>
              <div class="item-info">
                <div class="item-name">
                  {{ p.name }}
                  <el-tag size="small" :type="p.is_checked_in ? 'success' : 'info'" effect="dark">
                    {{ p.is_checked_in ? '已签到' : '未签到' }}
                  </el-tag>
                </div>
                <div class="item-detail" v-if="p.is_checked_in && p.weather_info">
                  <span class="weather-emoji">{{ weatherEmoji(p.weather_info.weather) }}</span>
                  <span class="weather-temp">{{ p.weather_info.temperature }}°</span>
                  <span class="weather-text">{{ p.weather_info.weather }}</span>
                  <span class="weather-wind">{{ p.weather_info.winddirection }}{{ p.weather_info.windpower }}级</span>
                </div>
                <div class="item-detail no-data" v-else-if="p.is_checked_in">
                  暂无天气数据
                </div>
                <div class="item-detail no-data" v-else>
                  未签到，无天气数据
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>
        <el-tab-pane label="车辆" name="vehicles">
          <div class="tab-header">
            <span class="tab-title">作业车辆</span>
            <span class="tab-count">{{ (props.vehicleList || []).length }}</span>
          </div>
          <div class="items-list">
            <div
              v-for="v in (props.vehicleList || [])"
              :key="v.id"
              class="vehicle-item"
              :class="{ active: v.is_reporting }"
              @click="$emit('flyToVehicle', v)"
            >
              <div class="vehicle-icon" :style="{ opacity: v.is_reporting ? 1 : 0.5 }">&#x1F698;</div>
              <div class="item-info">
                <div class="item-name">
                  {{ v.plate }}
                  <el-tag size="small" :type="v.is_reporting ? 'success' : 'info'" effect="dark">
                    {{ v.is_reporting ? '在线' : '离线' }}
                  </el-tag>
                </div>
                <div class="item-detail">
                  {{ v.driver_name }} · {{ v.vehicle_type }}
                </div>
              </div>
            </div>
          </div>
        </el-tab-pane>
      </el-tabs>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { weatherEmoji } from "../utils/weather";

const props = defineProps<{
  vehicleList?: any[];
}>();

defineEmits<{
  flyToPersonnel: [p: any];
  flyToVehicle: [v: any];
}>();

const collapsed = ref(false);
const activeTab = ref("personnel");
const personnelList = ref<any[]>([]);
let refreshTimer: ReturnType<typeof setInterval>;

const AVATAR_COLORS = [
  "#409eff", "#67c23a", "#e6a23c", "#f56c6c", "#53a8e5",
  "#337ecc", "#529b2e", "#b88230", "#c45656", "#73767a",
];

function avatarColor(name: string): string {
  let hash = 0;
  for (let i = 0; i < name.length; i++) hash = name.charCodeAt(i) + ((hash << 5) - hash);
  return AVATAR_COLORS[Math.abs(hash) % AVATAR_COLORS.length];
}

async function loadData() {
  try {
    const resp = await fetch("/api/personnel/with-weather");
    personnelList.value = await resp.json();
  } catch { /* silent */ }
}

onMounted(() => {
  loadData();
  refreshTimer = setInterval(loadData, 30000);
});

onUnmounted(() => {
  clearInterval(refreshTimer);
});
</script>

<style scoped>
.side-panel {
  position: absolute;
  top: 10px;
  left: 10px;
  z-index: 20;
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.12);
  width: 290px;
  max-height: calc(100% - 120px);
  display: flex;
  flex-direction: column;
  transition: width 0.2s;
  overflow: hidden;
}
.side-panel.collapsed { width: 36px; }
.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  background: linear-gradient(135deg, #1a1a2e, #16213e);
  color: #fff;
  cursor: pointer;
  user-select: none;
  flex-shrink: 0;
  min-height: 40px;
}
.panel-header-title { font-size: 13px; font-weight: 600; white-space: nowrap; }
.panel-toggle-icon { font-size: 12px; color: rgba(255,255,255,0.7); flex-shrink: 0; }
.panel-body { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.panel-tabs { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
.panel-tabs :deep(.el-tabs__header) { margin: 0 12px; flex-shrink: 0; }
.panel-tabs :deep(.el-tabs__item) { font-size: 13px; height: 36px; line-height: 36px; }
.panel-tabs :deep(.el-tabs__content) { flex: 1; min-height: 0; overflow: hidden; }
.panel-tabs :deep(.el-tab-pane) { height: 100%; display: flex; flex-direction: column; }
.tab-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0 4px 6px;
  flex-shrink: 0;
}
.tab-title { color: #909399; font-size: 11px; letter-spacing: 1px; }
.tab-count {
  color: #409eff;
  background: #ecf5ff;
  padding: 1px 8px;
  border-radius: 10px;
  font-size: 11px;
  font-weight: 600;
}
.items-list {
  flex: 1;
  overflow-y: auto;
  padding: 0 4px 4px;
  min-height: 0;
  max-height: calc(100vh - 360px);
}
.items-list::-webkit-scrollbar { width: 4px; }
.items-list::-webkit-scrollbar-thumb { background: #ddd; border-radius: 2px; }
.person-item, .vehicle-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 8px;
  border-radius: 8px;
  margin-bottom: 2px;
  cursor: pointer;
  transition: background 0.15s;
}
.person-item:hover, .vehicle-item:hover { background: #f5f7fa; }
.person-item.checked { border-left: 2px solid #67c23a; padding-left: 6px; }
.vehicle-item.active { border-left: 2px solid #67c23a; padding-left: 6px; }
.item-avatar {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  flex-shrink: 0;
}
.vehicle-icon { font-size: 20px; flex-shrink: 0; }
.item-info { flex: 1; min-width: 0; }
.item-name {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #303133;
  font-size: 13px;
  font-weight: 500;
}
.item-detail {
  color: #909399;
  font-size: 11px;
  margin-top: 2px;
  display: flex;
  align-items: center;
  gap: 6px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.item-detail.no-data { font-style: italic; }
.weather-emoji { font-size: 14px; }
.weather-temp { color: #e6a23c; font-weight: 600; }
.weather-text { color: #606266; }
.weather-wind { color: #909399; }
</style>
