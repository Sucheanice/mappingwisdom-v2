<template>
  <div class="dashboard">
    <div class="dash-grid">
      <div class="dash-card">
        <div class="card-icon personnel-icon">&#x1F465;</div>
        <div class="card-title">人员概览</div>
        <div class="card-stats">
          <div class="stat-item">
            <span class="stat-num">{{ summary.total_personnel }}</span>
            <span class="stat-label">总人数</span>
          </div>
          <div class="stat-item">
            <span class="stat-num green">{{ summary.checked_in_count }}</span>
            <span class="stat-label">已签到</span>
          </div>
        </div>
        <el-progress :percentage="checkinPercent" :stroke-width="6" color="#67c23a" />
      </div>

      <div class="dash-card">
        <div class="card-icon vehicle-icon">&#x1F699;</div>
        <div class="card-title">车辆状态</div>
        <div class="card-stats">
          <div class="stat-item">
            <span class="stat-num">{{ summary.total_vehicles }}</span>
            <span class="stat-label">总车辆</span>
          </div>
          <div class="stat-item">
            <span class="stat-num green">{{ summary.reporting_vehicles }}</span>
            <span class="stat-label">上报中</span>
          </div>
          <div class="stat-item">
            <span class="stat-num muted">{{ (summary.total_vehicles || 0) - (summary.reporting_vehicles || 0) }}</span>
            <span class="stat-label">离线</span>
          </div>
        </div>
      </div>

      <div class="dash-card">
        <div class="card-icon alert-icon">&#x26A0;</div>
        <div class="card-title">今日告警</div>
        <div class="card-stats">
          <div class="stat-item">
            <span class="stat-num">{{ summary.today_alerts }}</span>
            <span class="stat-label">总计</span>
          </div>
          <div class="stat-item">
            <span class="stat-num" :class="summary.today_eq_alerts > 0 ? 'red' : 'muted'">{{ summary.today_eq_alerts }}</span>
            <span class="stat-label">地震</span>
          </div>
        </div>
        <div class="alert-chips">
          <el-tag type="danger" size="small" effect="plain">极端 {{ summary.alert_by_level?.extreme || 0 }}</el-tag>
          <el-tag type="warning" size="small" effect="plain">严重 {{ summary.alert_by_level?.severe || 0 }}</el-tag>
          <el-tag type="info" size="small" effect="plain">普通 {{ summary.alert_by_level?.normal || 0 }}</el-tag>
        </div>
      </div>

      <div class="dash-card dash-card-wide">
        <div class="card-icon city-icon">&#x1F3D9;</div>
        <div class="card-title">城市天气</div>
        <div class="city-grid">
          <div v-for="c in summary.cities_weather" :key="c.city" class="city-item">
            <span class="city-name">{{ c.city }}</span>
            <span class="city-temp" v-if="c.weather">
              {{ weatherEmoji(c.weather.weather) }} {{ c.weather.temperature }}°
            </span>
            <span class="city-temp muted" v-else>—</span>
          </div>
        </div>
        <el-empty v-if="!summary.cities_weather?.length" description="暂无数据" :image-size="40" />
      </div>

      <div class="dash-card dash-card-wide">
        <div class="card-icon recent-icon">&#x1F4CB;</div>
        <div class="card-title">最近告警</div>
        <div class="alert-list">
          <div v-for="a in summary.recent_alerts" :key="a.id" class="alert-row">
            <el-tag :type="levelTagType(a.level)" size="small">{{ levelLabel(a.level) }}</el-tag>
            <span class="alert-msg">{{ a.message }}</span>
            <span class="alert-time">{{ formatTime(a.created_at) }}</span>
          </div>
        </div>
        <el-empty v-if="!summary.recent_alerts?.length" description="暂无告警" :image-size="40" />
      </div>

      <div class="dash-card">
        <div class="card-icon status-icon">&#x2699;</div>
        <div class="card-title">系统状态</div>
        <div class="status-list">
          <div class="status-row">
            <span class="status-dot" :class="{ on: wsConnected }"></span>
            <span>{{ wsConnected ? 'WebSocket 已连接' : 'WebSocket 离线' }}</span>
          </div>
          <div class="status-row">
            <span class="status-detail">上次更新</span>
            <span class="status-value">{{ summary.last_weather_update ? formatTime(summary.last_weather_update) : '—' }}</span>
          </div>
          <div class="status-row">
            <span class="status-detail">自动监控</span>
            <el-tag size="small" type="info">已禁用</el-tag>
          </div>
          <div class="status-row">
            <span class="status-detail">数据库</span>
            <span class="status-value">MySQL</span>
          </div>
          <div v-if="summary.latest_earthquake" class="status-row">
            <span class="status-detail">最近地震</span>
            <span class="status-value">M{{ summary.latest_earthquake.magnitude.toFixed(1) }} {{ summary.latest_earthquake.location }}</span>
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
  today_eq_alerts: number;
  alert_by_level: Record<string, number>;
  cities_weather: { city: string; weather: Record<string, string> | null }[];
  recent_alerts: { id: number; level: string; message: string; created_at: string }[];
  last_weather_update: string | null;
  latest_earthquake: { magnitude: number; location: string; depth: number; time: string } | null;
}

const summary = ref<DashboardSummary>({
  total_personnel: 0, checked_in_count: 0,
  total_vehicles: 0, reporting_vehicles: 0,
  today_alerts: 0, today_eq_alerts: 0, alert_by_level: {},
  cities_weather: [], recent_alerts: [],
  last_weather_update: null,
  latest_earthquake: null,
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

function levelTagType(level: string) {
  if (level === "extreme") return "danger";
  if (level === "severe") return "warning";
  return "info";
}

function levelLabel(level: string) {
  if (level === "extreme") return "极端";
  if (level === "severe") return "严重";
  return "普通";
}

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
  background: #f5f7fa;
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
  background: #fff;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
  padding: 16px 20px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.04);
}
.dash-card-wide { grid-column: span 2; }
@media (max-width: 1000px) { .dash-card-wide { grid-column: span 1; } }

.card-icon { font-size: 20px; margin-bottom: 2px; }
.card-title {
  font-size: 14px;
  font-weight: 600;
  color: #909399;
  margin-bottom: 12px;
}
.card-stats { display: flex; gap: 24px; margin-bottom: 10px; }
.stat-item { display: flex; flex-direction: column; }
.stat-num {
  font-size: 28px;
  font-weight: 700;
  color: #409eff;
  line-height: 1.2;
}
.stat-num.green { color: #67c23a; }
.stat-num.muted { color: #909399; }
.stat-num.red { color: #f56c6c; }
.stat-label { font-size: 12px; color: #909399; margin-top: 2px; }

.alert-chips { display: flex; gap: 8px; margin-top: 8px; flex-wrap: wrap; }

.city-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 6px 16px;
  max-height: 180px;
  overflow-y: auto;
}
.city-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 5px 0;
  border-bottom: 1px solid #f2f3f5;
  font-size: 13px;
}
.city-name { color: #606266; }
.city-temp { color: #e6a23c; font-weight: 500; }
.city-temp.muted { color: #c0c4cc; font-weight: 400; }

.alert-list { max-height: 180px; overflow-y: auto; }
.alert-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0;
  border-bottom: 1px solid #f2f3f5;
  font-size: 12px;
}
.alert-msg {
  flex: 1;
  color: #606266;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.alert-time { color: #c0c4cc; white-space: nowrap; }

.status-list { display: flex; flex-direction: column; gap: 4px; }
.status-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 0;
  font-size: 13px;
  color: #606266;
}
.status-detail { flex: 1; color: #909399; min-width: 60px; }
.status-value { color: #303133; font-weight: 500; }
.status-dot {
  width: 8px; height: 8px;
  border-radius: 50%;
  background: #f56c6c;
  flex-shrink: 0;
}
.status-dot.on { background: #67c23a; }
</style>
