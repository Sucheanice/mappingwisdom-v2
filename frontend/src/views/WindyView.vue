<template>
  <div class="windy-page">
    <!-- Top bar -->
    <div class="windy-topbar">
      <el-button size="small" @click="$router.push('/map')" text>&#x2190; 地图监控</el-button>
      <div class="topbar-status">
        <el-button size="small" @click="updateAllWeather" :loading="weatherUpdating" text>更新天气</el-button>
        <span v-if="lastWeatherUpdate" class="stats-text">上次: {{ formatTime(lastWeatherUpdate) }}</span>
        <el-tag v-if="wsConnected" type="success" effect="dark" size="small">实时</el-tag>
        <el-tag v-else type="info" effect="plain" size="small">离线</el-tag>
        <span class="stats-text">{{ locationReports.length }} 标记</span>
      </div>
    </div>

    <!-- Overlay picker (right side, like windy.com) -->
    <div class="overlay-picker">
      <div class="overlay-title">图层</div>
      <div
        v-for="o in overlays"
        :key="o.key"
        class="overlay-item"
        :class="{ active: windyProduct === o.key }"
        @click="setWindyProduct(o.key)"
      >
        <span class="overlay-icon">{{ o.icon }}</span>
        <span class="overlay-label">{{ o.label }}</span>
      </div>
    </div>

    <!-- Map container -->
    <div id="windy" ref="windyRef" class="windy-map"></div>

    <!-- Sidebar panels -->
    <SidePanel :vehicleList="vehicleList" @flyToPersonnel="onFlyToPersonnel" @flyToVehicle="onFlyToVehicle" />
    <ChatPanel />

    <!-- Temp legend -->
    <div class="temp-legend">
      <div class="legend-title">温度</div>
      <div class="legend-bar"></div>
      <div class="legend-labels"><span>-20°</span><span>0°</span><span>20°</span><span>40°</span></div>
    </div>

    <!-- Weather detail drawer -->
    <el-drawer v-model="infoVisible" :title="selectedVehicleTrack ? '车辆轨迹' : '位置详情'" size="360px">
      <template v-if="selectedVehicleTrack">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="车牌">{{ selectedVehicleTrack.vehicle?.plate }}</el-descriptions-item>
          <el-descriptions-item label="车型">{{ selectedVehicleTrack.vehicle?.vehicle_type }}</el-descriptions-item>
          <el-descriptions-item label="驾驶员">{{ selectedVehicleTrack.vehicle?.driver_name }}</el-descriptions-item>
          <el-descriptions-item label="电话">{{ selectedVehicleTrack.vehicle?.driver_phone }}</el-descriptions-item>
          <el-descriptions-item label="轨迹点数">{{ selectedVehicleTrack.count }}</el-descriptions-item>
        </el-descriptions>
        <el-button style="margin-top:12px" size="small" @click="clearTrack">清除轨迹</el-button>
      </template>
      <template v-else-if="selectedReport">
        <el-descriptions :column="1" border>
          <el-descriptions-item label="人员">{{ selectedReport.personnel?.name }}</el-descriptions-item>
          <el-descriptions-item label="地址">{{ selectedReport.address }}</el-descriptions-item>
          <el-descriptions-item label="城市">{{ selectedReport.city }}</el-descriptions-item>
          <el-descriptions-item label="经度">{{ selectedReport.longitude.toFixed(4) }}</el-descriptions-item>
          <el-descriptions-item label="纬度">{{ selectedReport.latitude.toFixed(4) }}</el-descriptions-item>
        </el-descriptions>
        <template v-if="hasWeather(selectedReport.weather_info)">
          <div class="weather-hero">
            <span class="weather-emoji-lg">{{ weatherEmoji(selectedReport.weather_info.weather) }}</span>
            <span class="weather-temp-lg">{{ selectedReport.weather_info.temperature }}°C</span>
            <span class="weather-desc">{{ selectedReport.weather_info.weather }}</span>
          </div>
          <el-descriptions :column="2" border size="small">
            <el-descriptions-item label="体感温度">{{ selectedReport.weather_info.feelsLike || '-' }}°C</el-descriptions-item>
            <el-descriptions-item label="湿度">{{ selectedReport.weather_info.humidity || '-' }}%</el-descriptions-item>
            <el-descriptions-item label="能见度">{{ selectedReport.weather_info.visibility || '-' }}km</el-descriptions-item>
            <el-descriptions-item label="气压">{{ selectedReport.weather_info.pressure || '-' }}hPa</el-descriptions-item>
            <el-descriptions-item label="风向">{{ selectedReport.weather_info.winddirection || '-' }}</el-descriptions-item>
            <el-descriptions-item label="风力">{{ selectedReport.weather_info.windpower || '-' }}级</el-descriptions-item>
            <el-descriptions-item label="观测时间" :span="2">{{ selectedReport.weather_info.reporttime || '-' }}</el-descriptions-item>
          </el-descriptions>
          <el-collapse style="margin-top:12px">
            <el-collapse-item title="7天预报" @click="loadForecast(selectedReport.city)">
              <div v-if="forecastLoading" style="text-align:center;padding:12px">加载中...</div>
              <div v-else-if="forecastData.length" class="forecast-list">
                <div v-for="d in forecastData" :key="d.date" class="forecast-day">
                  <span class="fc-date">{{ d.date.slice(5) }}</span>
                  <span class="fc-icon">{{ weatherEmoji(d.dayweather) }}</span>
                  <span class="fc-temp">{{ d.nighttemp }}~{{ d.daytemp }}°</span>
                  <span class="fc-desc">{{ d.dayweather }}</span>
                </div>
              </div>
              <el-empty v-else description="暂无预报数据" :image-size="40" />
            </el-collapse-item>
          </el-collapse>
        </template>
        <el-empty v-else description="暂无天气数据" />
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, onUnmounted } from "vue";
import { ElMessage } from "element-plus";
import ChatPanel from "../components/ChatPanel.vue";
import SidePanel from "../components/SidePanel.vue";
import { personnelApi, locationApi, type Personnel, type LocationReport } from "../api";
import { weatherEmoji } from "../utils/weather";
import { formatTime } from "../utils/time";

const WINDY_KEY = "aGVEVW9k0jC0EnrGihpCM1xLXpa7K0Bp";
const DEFAULT_CENTER: [number, number] = [30.67, 104.07];
const WS_MAX_RECONNECT_DELAY = 30000;

// ── Refs ────────────────────────────────────────────────────────────
const windyRef = ref<HTMLElement | null>(null);
const selectedReport = ref<LocationReport>();
const selectedVehicleTrack = ref<any>(null);
const infoVisible = ref(false);
const wsConnected = ref(false);
const weatherUpdating = ref(false);
const lastWeatherUpdate = ref("");
const vehicleList = ref<any[]>([]);
const forecastData = ref<any[]>([]);
const forecastLoading = ref(false);
const windyProduct = ref("wind");

const OVERLAY_META: Record<string, { label: string; icon: string }> = {
  wind: { label: "风", icon: "🌬️" },
  temp: { label: "温度", icon: "🌡️" },
  clouds: { label: "云", icon: "☁️" },
  rain: { label: "降水", icon: "🌧️" },
  rainAccu: { label: "降水累积", icon: "🌧️" },
  pressure: { label: "气压", icon: "📊" },
  gust: { label: "阵风", icon: "💨" },
  dewpoint: { label: "露点", icon: "💧" },
  rh: { label: "湿度", icon: "💦" },
  waves: { label: "海浪", icon: "🌊" },
  snowAccu: { label: "积雪", icon: "❄️" },
  cape: { label: "CAPE", icon: "⛈️" },
};
const overlays = ref<{ key: string; label: string; icon: string }[]>([]);

const personnelList = ref<Personnel[]>([]);
const locationReports = ref<LocationReport[]>([]);

let windyMap: any = null;    // Leaflet L.Map instance
let windyApi: any = null;    // windyAPI
let ws: WebSocket | null = null;
let wsReconnectDelay = 1000;
let wsDestroyed = false;
let personnelMarkers: any[] = [];
let vehicleMarkers: any[] = [];
let trackLine: any = null;
const lastForecastCity = ref("");

// ── Temp color ──────────────────────────────────────────────────────
function tempColor(t: number): string {
  if (t <= -20) return "#1a6dd4";
  if (t <= 0) return "#409eff";
  if (t <= 15) return "#67c23a";
  if (t <= 30) return "#e6a23c";
  return "#f56c6c";
}

function hasWeather(w: Record<string, string> | null) {
  return w && Object.keys(w).length > 0;
}

// ── Load scripts + init Windy ───────────────────────────────────────
function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = src;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error(`Failed to load ${src}`));
    document.head.appendChild(s);
  });
}

async function initWindy() {
  if (!windyRef.value) return;
  await loadScript("https://unpkg.com/leaflet@1.4.0/dist/leaflet.js");
  await loadScript("https://api.windy.com/assets/map-forecast/libBoot.js");

  const options = {
    key: WINDY_KEY,
    lat: DEFAULT_CENTER[0],
    lon: DEFAULT_CENTER[1],
    zoom: 5,
  };

  (window as any).windyInit(options, (api: any) => {
    windyApi = api;
    windyMap = api.map;
    windyMap.attributionControl.setPrefix("");

    // Discover available overlays
    setTimeout(() => {
      if (windyApi && windyApi.store) {
        const allowed: string[] = windyApi.store.getAllowed("overlay") || [];
        overlays.value = allowed
          .filter((k: string) => OVERLAY_META[k])
          .map((k: string) => ({ key: k, ...OVERLAY_META[k] }));
        // Default to wind if current product not in allowed list
        if (overlays.value.length > 0 && !overlays.value.find(o => o.key === windyProduct.value)) {
          windyProduct.value = overlays.value[0].key;
          windyApi.store.set("overlay", overlays.value[0].key);
        }
      }
    }, 500);

    loadData();
    connectWs();
  });
}

// ── Markers ─────────────────────────────────────────────────────────
function updatePersonnelMarkers() {
  if (!windyMap) return;
  personnelMarkers.forEach((m) => windyMap.removeLayer(m));
  personnelMarkers = [];

  locationReports.value.forEach((r) => {
    const isCheckedIn = r.personnel?.is_checked_in;
    const wi = r.weather_info;
    const tempVal = isCheckedIn && wi?.temperature != null ? parseFloat(wi.temperature) : null;

    // Circle marker
    const color = tempVal != null ? tempColor(tempVal) : "#909399";
    const radius = tempVal != null ? Math.max(5, Math.min(10, (tempVal + 20) / 60 * 20 + 5)) : 4;

    const circle = (window as any).L.circleMarker([r.latitude, r.longitude], {
      radius,
      color: "#fff",
      weight: 2,
      fillColor: color,
      fillOpacity: 0.9,
    }).addTo(windyMap);

    circle.on("click", () => {
      selectedReport.value = r;
      selectedVehicleTrack.value = null;
      infoVisible.value = true;
    });

    // Label
    let labelText = r.personnel?.name || "";
    if (isCheckedIn && wi?.weather) {
      const parts = [weatherEmoji(wi.weather), wi.temperature + "°"];
      if (wi.winddirection) parts.push(wi.winddirection + wi.windpower + "级");
      if (wi.humidity) parts.push(wi.humidity + "%");
      labelText += "<br>" + parts.join(" ");
    } else if (!isCheckedIn) {
      labelText += "<br>离线";
    }

    const label = (window as any).L.tooltip({
      permanent: true,
      direction: "top",
      offset: [0, -radius - 4],
      className: "windy-person-label",
    })
      .setLatLng([r.latitude, r.longitude])
      .setContent(`<div style="text-align:center;font-size:12px;line-height:1.3;text-shadow:0 0 2px #fff">${labelText}</div>`)
      .addTo(windyMap);

    personnelMarkers.push(circle);
    personnelMarkers.push(label);
  });
}

function updateVehicleMarkers() {
  if (!windyMap) return;
  vehicleMarkers.forEach((m) => windyMap.removeLayer(m));
  vehicleMarkers = [];

  const L = (window as any).L;
  vehicleList.value.forEach((v: any) => {
    if (!v.latest_lat || !v.latest_lng) return;
    const icon = L.divIcon({
      className: "windy-vehicle-icon",
      html: `<div style="text-align:center">
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 30" width="22" height="22">
          <polygon points="15,2 4,26 26,26" fill="#409EFF" stroke="#fff" stroke-width="2"/>
        </svg>
        <div style="font-size:9px;font-weight:bold;color:#333;text-shadow:0 0 2px #fff;margin-top:-2px">${v.plate}</div>
      </div>`,
      iconSize: [48, 28],
      iconAnchor: [24, 26],
    });
    const marker = L.marker([v.latest_lat, v.latest_lng], { icon }).addTo(windyMap);
    marker.on("click", () => fetchVehicleTrack(v.id));
    vehicleMarkers.push(marker);
  });
}

// ── Data loading ────────────────────────────────────────────────────
async function loadData() {
  try {
    const [p, l] = await Promise.all([personnelApi.list(), locationApi.list()]);
    personnelList.value = p;
    locationReports.value = l;
    updatePersonnelMarkers();
    await Promise.all([loadVehicles(), loadLastWeatherUpdate()]);
  } catch {
    ElMessage.error("数据加载失败，请确认后端服务已启动");
  }
}

async function loadVehicles() {
  try {
    const resp = await fetch("/api/vehicles");
    if (!resp.ok) return;
    const data = await resp.json();
    const results = await Promise.allSettled(
      data.map((v: any) => fetch(`/api/vehicles/${v.id}/track?days=1`).then((r) => r.json()))
    );
    data.forEach((v: any, i: number) => {
      const result = results[i];
      if (result.status !== "fulfilled") return;
      const td = result.value;
      if (td?.track?.length > 0) {
        const last = td.track[td.track.length - 1];
        v.latest_lat = last.latitude;
        v.latest_lng = last.longitude;
      }
    });
    vehicleList.value = data;
    updateVehicleMarkers();
  } catch { /* silent */ }
}

async function loadLastWeatherUpdate() {
  try {
    const resp = await fetch("/api/weather/last-update");
    const data = await resp.json();
    if (data.last_update) lastWeatherUpdate.value = data.last_update;
  } catch { /* silent */ }
}

// ── WebSocket ───────────────────────────────────────────────────────
function connectWs() {
  if (wsDestroyed) return;
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${protocol}//${location.host}/ws/alerts`);
  ws.onopen = () => { wsConnected.value = true; wsReconnectDelay = 1000; };
  ws.onclose = () => {
    wsConnected.value = false;
    if (!wsDestroyed) {
      setTimeout(connectWs, wsReconnectDelay);
      wsReconnectDelay = Math.min(wsReconnectDelay * 2, WS_MAX_RECONNECT_DELAY);
    }
  };
  ws.onerror = () => { wsConnected.value = false; };
  ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      ElMessage.warning(`天气告警: ${data.personnel_name} - ${data.message}`);
      loadData();
    } catch { /* malformed message */ }
  };
}

// ── Update weather ───────────────────────────────────────────────────
async function updateAllWeather() {
  weatherUpdating.value = true;
  ElMessage.info("正在更新所有城市天气，请稍候...");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30000);
  try {
    const resp = await fetch("/api/weather/update", { method: "POST", signal: controller.signal });
    clearTimeout(timer);
    const data = await resp.json();
    if (data.status === "ok") {
      ElMessage.success(`天气已更新: ${data.cities_checked} 个城市, ${data.alerts_generated} 条告警`);
      lastWeatherUpdate.value = data.fetched_at;
      try { await loadData(); } catch { /* non-critical */ }
    } else {
      ElMessage.warning(data.message || "没有位置数据");
    }
  } catch (e: any) {
    if (controller.signal.aborted) {
      ElMessage.error("天气更新超时（30秒），请检查网络或后端服务");
    } else {
      ElMessage.error("天气更新失败，请确认后端服务已启动");
    }
  } finally {
    weatherUpdating.value = false;
  }
}

async function fetchVehicleTrack(vehicleId: number) {
  try {
    const resp = await fetch(`/api/vehicles/${vehicleId}/track?days=3`);
    const data = await resp.json();
    if (data.track.length >= 2) {
      if (trackLine) windyMap.removeLayer(trackLine);
      const L = (window as any).L;
      trackLine = L.polyline(
        data.track.map((t: any) => [t.latitude, t.longitude]),
        { color: "#f56c6c", weight: 3 }
      ).addTo(windyMap);
      const last = data.track[data.track.length - 1];
      windyMap.flyTo([last.latitude, last.longitude], 12, { duration: 0.8 });
    } else {
      if (trackLine) { windyMap.removeLayer(trackLine); trackLine = null; }
    }
    selectedVehicleTrack.value = data;
    selectedReport.value = undefined;
    infoVisible.value = true;
  } catch { /* silent */ }
}

function clearTrack() {
  if (trackLine) { windyMap.removeLayer(trackLine); trackLine = null; }
  selectedVehicleTrack.value = null;
  infoVisible.value = false;
}

// ── Windy layer switching ───────────────────────────────────────────
function setWindyProduct(product: string) {
  windyProduct.value = product;
  if (!windyApi || !windyApi.store) return;
  try {
    windyApi.store.set("overlay", product, { forceChange: true });
  } catch (e) {
    console.warn("Windy layer switch failed:", e);
  }
}

// ── Navigation ──────────────────────────────────────────────────────
function onFlyToPersonnel(p: any) {
  if (!windyMap) return;
  const report = locationReports.value.find((r: any) => r.personnel_id === p.id);
  if (report) {
    windyMap.flyTo([report.latitude, report.longitude], 14, { duration: 0.8 });
    if (p.latest_city && p.weather_info) {
      selectedReport.value = report;
      selectedVehicleTrack.value = null;
      infoVisible.value = true;
    }
  }
}

function onFlyToVehicle(v: any) {
  fetchVehicleTrack(v.id);
}

// ── Forecast ────────────────────────────────────────────────────────
async function loadForecast(city: string) {
  if (!city || lastForecastCity.value === city) return;
  lastForecastCity.value = city;
  forecastData.value = [];
  forecastLoading.value = true;
  try {
    const resp = await fetch(`/api/weather/forecast?city=${encodeURIComponent(city)}`);
    if (resp.ok) {
      const data = await resp.json();
      forecastData.value = data.forecast || [];
    }
  } catch { /* silent */ } finally {
    forecastLoading.value = false;
  }
}

// ── Lifecycle ───────────────────────────────────────────────────────
watch(infoVisible, (v) => { if (!v) { lastForecastCity.value = ""; forecastData.value = []; } });
onMounted(() => { initWindy().catch((e) => console.error("Windy init failed:", e)); });

onUnmounted(() => {
  wsDestroyed = true;
  ws?.close();
  if (windyMap) {
    personnelMarkers.forEach((m) => windyMap.removeLayer(m));
    vehicleMarkers.forEach((m) => windyMap.removeLayer(m));
    if (trackLine) windyMap.removeLayer(trackLine);
    windyMap.remove();
  }
  // Clean up Windy DOM artifacts
  ["#bottom", "#logo", "#mobile-windy-link"].forEach((sel) => {
    document.querySelectorAll(sel).forEach((el) => el.remove());
  });
});
</script>

<style>
/* Override Windy global styles in this page */
.windy-page #bottom .logo { display: none !important; }
.windy-page #logo { display: none !important; }
.windy-page #mobile-windy-link { display: none !important; }

/* Personnel tooltip labels on Windy map */
.windy-person-label {
  background: none !important;
  border: none !important;
  box-shadow: none !important;
}
.windy-person-label::before { display: none !important; }

/* Vehicle icon containers */
.windy-vehicle-icon { background: none !important; border: none !important; }
</style>

<style scoped>
.windy-page {
  position: relative;
  width: 100%;
  height: 100%;
  background: #1a1a2e;
}

/* ── Top bar ────────────────────────────────────────────────── */
.windy-topbar {
  position: absolute;
  top: 10px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 1000;
  display: flex;
  align-items: center;
  gap: 12px;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
  border-radius: 8px;
  padding: 4px 14px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
}
.topbar-status { display: flex; align-items: center; gap: 8px; }
.stats-text { font-size: 12px; color: #909399; white-space: nowrap; }

/* ── Overlay picker (right side) ─────────────────────────────── */
.overlay-picker {
  position: absolute;
  right: 12px;
  top: 80px;
  z-index: 1000;
  background: rgba(255, 255, 255, 0.92);
  backdrop-filter: blur(10px);
  border-radius: 10px;
  padding: 6px;
  box-shadow: 0 2px 16px rgba(0, 0, 0, 0.12);
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.overlay-title {
  font-size: 10px;
  color: #909399;
  text-align: center;
  padding: 2px 0 4px;
  letter-spacing: 1px;
  text-transform: uppercase;
}
.overlay-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 6px;
  cursor: pointer;
  transition: background 0.15s;
  user-select: none;
}
.overlay-item:hover { background: rgba(64, 158, 255, 0.08); }
.overlay-item.active { background: #409eff; }
.overlay-item.active .overlay-label { color: #fff; }
.overlay-icon { font-size: 16px; width: 22px; text-align: center; }
.overlay-label { font-size: 12px; color: #303133; font-weight: 500; }

/* ── Windy map container ───────────────────────────────────────── */
.windy-map {
  width: 100%;
  height: 100%;
}

/* ── Temp legend ────────────────────────────────────────────────── */
.temp-legend {
  position: absolute;
  bottom: 80px;
  left: 10px;
  z-index: 1000;
  background: rgba(255, 255, 255, 0.92);
  border-radius: 8px;
  padding: 8px 10px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.1);
  width: 180px;
}
.legend-title { font-size: 11px; font-weight: 600; color: #606266; margin-bottom: 4px; }
.legend-bar {
  height: 8px;
  border-radius: 4px;
  background: linear-gradient(to right, #1a6dd4, #409eff, #67c23a, #e6a23c, #f56c6c);
}
.legend-labels { display: flex; justify-content: space-between; margin-top: 2px; color: #909399; font-size: 10px; }

/* ── Weather drawer ─────────────────────────────────────────────── */
.weather-hero {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 0;
  margin-top: 8px;
}
.weather-emoji-lg { font-size: 36px; }
.weather-temp-lg { font-size: 28px; font-weight: 700; color: #e6a23c; }
.weather-desc { font-size: 14px; color: #606266; }
.forecast-list { display: flex; flex-direction: column; gap: 4px; }
.forecast-day {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 4px 8px;
  border-radius: 4px;
  background: #f5f7fa;
  font-size: 13px;
}
.fc-date { color: #909399; min-width: 42px; }
.fc-icon { font-size: 16px; }
.fc-temp { color: #e6a23c; font-weight: 600; min-width: 72px; }
.fc-desc { color: #303133; }
</style>
