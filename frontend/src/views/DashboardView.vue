<template>
  <div class="dashboard">
    <div class="dash-grid">
      <div class="dash-card card-personnel">
        <div class="card-header">人员概览</div>
        <div class="card-body">
          <div class="stat-row">
            <span class="stat-num">{{ summary.total_personnel }}</span>
            <span class="stat-label">总人数</span>
          </div>
          <div class="stat-row">
            <span class="stat-num green">{{ summary.checked_in_count }}</span>
            <span class="stat-label">已签到</span>
          </div>
          <el-progress
            :percentage="checkinPercent"
            :color="'#67c23a'"
            :stroke-width="8"
            style="margin-top:8px"
          />
        </div>
      </div>

      <div class="dash-card card-vehicles">
        <div class="card-header">车辆状态</div>
        <div class="card-body">
          <div class="stat-row">
            <span class="stat-num">{{ summary.total_vehicles }}</span>
            <span class="stat-label">总车辆</span>
          </div>
          <div class="stat-row">
            <span class="stat-num green">{{ summary.reporting_vehicles }}</span>
            <span class="stat-label">上报中</span>
          </div>
          <div class="stat-row">
            <span class="stat-num muted">{{ (summary.total_vehicles || 0) - (summary.reporting_vehicles || 0) }}</span>
            <span class="stat-label">离线</span>
          </div>
        </div>
      </div>

      <div class="dash-card card-alerts">
        <div class="card-header">今日告警</div>
        <div class="card-body">
          <div class="alert-chips">
            <el-tag type="danger" size="large" effect="dark">极端 {{ summary.alert_by_level?.extreme || 0 }}</el-tag>
            <el-tag type="warning" size="large" effect="dark">严重 {{ summary.alert_by_level?.severe || 0 }}</el-tag>
            <el-tag type="info" size="large" effect="dark">普通 {{ summary.alert_by_level?.normal || 0 }}</el-tag>
          </div>
          <div class="stat-row" style="margin-top:12px">
            <span class="stat-num">{{ summary.today_alerts }}</span>
            <span class="stat-label">总计</span>
          </div>
        </div>
      </div>

      <div class="dash-card card-cities">
        <div class="card-header">城市天气</div>
        <div class="card-body city-scroll">
          <div v-for="c in summary.cities_weather" :key="c.city" class="city-item">
            <span class="city-name">{{ c.city }}</span>
            <span class="city-weather" v-if="c.weather">
              {{ weatherEmoji(c.weather.weather) }} {{ c.weather.temperature }}°
            </span>
            <span class="city-weather" v-else>—</span>
          </div>
          <el-empty v-if="!summary.cities_weather?.length" description="暂无数据" :image-size="32" />
        </div>
      </div>

      <div class="dash-card card-recent">
        <div class="card-header">最近告警</div>
        <div class="card-body">
          <div v-for="a in summary.recent_alerts" :key="a.id" class="alert-row">
            <el-tag :type="a.level === 'extreme' ? 'danger' : a.level === 'severe' ? 'warning' : 'info'" size="small" effect="dark">{{ a.level }}</el-tag>
            <span class="alert-msg">{{ a.message }}</span>
            <span class="alert-time">{{ formatTime(a.created_at) }}</span>
          </div>
          <el-empty v-if="!summary.recent_alerts?.length" description="暂无告警" :image-size="32" />
        </div>
      </div>

      <div class="dash-card card-status">
        <div class="card-header">系统状态</div>
        <div class="card-body">
          <div class="status-row">
            <span class="status-dot" :class="{ on: wsConnected }"></span>
            <span>{{ wsConnected ? 'WebSocket 已连接' : 'WebSocket 离线' }}</span>
          </div>
          <div class="status-row">
            <span class="status-label">上次天气更新</span>
            <span>{{ summary.last_weather_update ? formatTime(summary.last_weather_update) : '—' }}</span>
          </div>
          <div class="status-row">
            <span class="status-label">自动监控</span>
            <el-tag size="small" type="info">已禁用</el-tag>
          </div>
          <div class="status-row">
            <span class="status-label">数据库模式</span>
            <span>MySQL</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from "vue";
import { weatherEmoji } from "../utils/weather";
import { formatTime } from "../utils/time";

interface DashboardSummary {
  total_personnel: number;
  checked_in_count: number;
  total_vehicles: number;
  reporting_vehicles: number;
  today_alerts: number;
  alert_by_level: Record<string, number>;
  cities_weather: { city: string; weather: Record<string, string> | null }[];
  recent_alerts: { id: number; level: string; message: string; created_at: string }[];
  last_weather_update: string | null;
}

const summary = ref<DashboardSummary>({
  total_personnel: 0, checked_in_count: 0,
  total_vehicles: 0, reporting_vehicles: 0,
  today_alerts: 0, alert_by_level: {},
  cities_weather: [], recent_alerts: [],
  last_weather_update: null,
});
const wsConnected = ref(false);
let ws: WebSocket;
let wsReconnectDelay = 1000;
let wsDestroyed = false;
let refreshTimer: ReturnType<typeof setInterval>;

const checkinPercent = computed(() => {
  if (!summary.value.total_personnel) return 0;
  return Math.round((summary.value.checked_in_count / summary.value.total_personnel) * 100);
});


async function loadSummary() {
  try {
    const resp = await fetch("/api/dashboard/summary");
    if (resp.ok) summary.value = await resp.json();
  } catch { /* silent */ }
}

function connectWs() {
  if (wsDestroyed) return;
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${protocol}//${location.host}/ws/alerts`);
  ws.onopen = () => { wsConnected.value = true; wsReconnectDelay = 1000; };
  ws.onclose = () => {
    wsConnected.value = false;
    if (!wsDestroyed) {
      setTimeout(connectWs, wsReconnectDelay);
      wsReconnectDelay = Math.min(wsReconnectDelay * 2, 30000);
    }
  };
  ws.onerror = () => { wsConnected.value = false; };
}

onMounted(() => {
  loadSummary();
  connectWs();
  refreshTimer = setInterval(loadSummary, 30000);
});

onUnmounted(() => {
  wsDestroyed = true;
  clearInterval(refreshTimer);
  ws?.close();
});
</script>

<style scoped>
.dashboard {
  height: 100%;
  overflow-y: auto;
  padding: 20px;
  background: linear-gradient(135deg, #1a1a2e 0%, #16213e 50%, #0f3460 100%);
}
.dash-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  max-width: 1200px;
  margin: 0 auto;
}
@media (max-width: 1000px) { .dash-grid { grid-template-columns: repeat(2, 1fr); } }
@media (max-width: 640px) { .dash-grid { grid-template-columns: 1fr; } }
.dash-card {
  background: rgba(25, 28, 36, 0.88);
  backdrop-filter: blur(12px);
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.08);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.3);
  overflow: hidden;
}
.card-header {
  padding: 12px 16px;
  font-size: 14px;
  font-weight: 600;
  color: rgba(255,255,255,0.8);
  border-bottom: 1px solid rgba(255,255,255,0.06);
  letter-spacing: 1px;
}
.card-body { padding: 14px 16px; color: #e8e8e8; }
.stat-row { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.stat-num { font-size: 28px; font-weight: 700; color: #409eff; }
.stat-num.green { color: #67c23a; }
.stat-num.muted { color: #909399; }
.stat-label { font-size: 13px; color: rgba(255,255,255,0.5); }
.alert-chips { display: flex; gap: 10px; flex-wrap: wrap; }
.city-scroll { max-height: 180px; overflow-y: auto; }
.city-item {
  display: flex; justify-content: space-between; align-items: center;
  padding: 6px 0; border-bottom: 1px solid rgba(255,255,255,0.05);
  font-size: 13px;
}
.city-name { color: rgba(255,255,255,0.7); }
.city-weather { color: #e6a23c; font-weight: 500; }
.alert-row {
  display: flex; align-items: center; gap: 8px; padding: 6px 0;
  border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 12px;
}
.alert-msg { flex: 1; color: rgba(255,255,255,0.75); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.alert-time { color: rgba(255,255,255,0.4); white-space: nowrap; }
.status-row {
  display: flex; align-items: center; gap: 8px; padding: 6px 0;
  border-bottom: 1px solid rgba(255,255,255,0.05); font-size: 13px; color: rgba(255,255,255,0.7);
}
.status-label { flex: 1; color: rgba(255,255,255,0.5); }
.status-dot {
  width: 8px; height: 8px; border-radius: 50%; background: #f56c6c;
}
.status-dot.on { background: #67c23a; box-shadow: 0 0 6px #67c23a; }
</style>
