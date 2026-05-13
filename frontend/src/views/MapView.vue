<template>
  <div class="map-page">
    <div class="map-controls">
      <div class="controls-left"></div>
      <div class="controls-right">
        <el-button-group size="default" class="basemap-group">
          <el-button :type="currentBasemap === 'satellite' ? 'primary' : 'default'" @click="switchBasemap('satellite')">卫星</el-button>
          <el-button :type="currentBasemap === 'street' ? 'primary' : 'default'" @click="switchBasemap('street')">街道</el-button>
          <el-button :type="currentBasemap === 'topo' ? 'primary' : 'default'" @click="switchBasemap('topo')">简图</el-button>
        </el-button-group>
        <el-button size="default" :type="radarOn ? 'warning' : 'default'" @click="toggleRadar" :loading="radarLoading">降水雷达</el-button>
        <el-tooltip content="自动定时更新天气" placement="bottom">
          <el-switch
            v-model="autoMonitorEnabled"
            @change="toggleAutoMonitor"
            :loading="monitorLoading"
            active-text="自动"
            inactive-text="手动"
            inline-prompt
          />
        </el-tooltip>
        <el-input-number
          v-if="!autoMonitorEnabled"
          v-model="monitorInterval"
          :min="60"
          :max="3600"
          :step="60"
          size="small"
          controls-position="right"
          style="width: 110px"
          @change="updateMonitorInterval"
        />
        <span v-if="!autoMonitorEnabled" class="stats-text">{{ Math.round(monitorInterval / 60) }}分钟/次</span>
<el-button size="default" @click="$router.push('/windy')" type="info" plain>&#x1F32C; 综合气象</el-button>
<el-button size="default" @click="testEarthquake" type="danger" plain>模拟地震</el-button>
<el-button size="default" @click="updateAllWeather" :loading="weatherUpdating">更新天气</el-button>
        <span v-if="lastWeatherUpdate" class="stats-text">上次: {{ formatUpdateTime(lastWeatherUpdate) }}</span>
        <el-tag v-if="wsConnected" type="success" effect="dark" size="small">实时连接</el-tag>
        <el-tag v-else type="info" effect="plain" size="small">离线</el-tag>
        <span class="stats-text">{{ locationReports.length }} 个标记</span>
      </div>
    </div>
    <div ref="mapRef" class="map-container">
      <SidePanel :vehicleList="vehicleList" @flyToPersonnel="onFlyToPersonnel" @flyToVehicle="onFlyToVehicle" />
      <div class="zoom-label">Z{{ zoomLevel }}</div>
      <div class="temp-legend">
        <div class="legend-title">温度</div>
        <div class="legend-bar"></div>
        <div class="legend-labels"><span>-20°</span><span>0°</span><span>20°</span><span>40°</span></div>
      </div>
      <div v-if="eqAlert" class="eq-notification" @click="onEqNotifClick">
        <span class="eq-notif-icon">&#x1F30B;</span>
        <span class="eq-notif-text">M{{ eqAlert.magnitude.toFixed(1) }} {{ eqAlert.location }} 深度{{ eqAlert.depth }}km</span>
        <span class="eq-notif-close" @click.stop="dismissEqAlert">&times;</span>
      </div>
      <div class="radar-bar" v-if="radarFrames.length > 0">
        <el-button size="small" circle @click="radarPlaying ? stopRadarAnim() : startRadarAnim()">
          <span v-if="radarPlaying">&#10074;&#10074;</span>
          <span v-else>&#9654;</span>
        </el-button>
        <el-slider
          v-model="radarFrameIdx"
          :min="0"
          :max="radarFrames.length - 1"
          :step="1"
          size="small"
          class="radar-slider"
          @change="seekRadarFrame"
        />
        <span class="radar-frame-label">{{ radarFrameIdx + 1 }}/{{ radarFrames.length }}</span>
        <span class="radar-time-label">{{ currentRadarTime }}</span>
        <el-button size="small" circle @click="stopRadar">&#10005;</el-button>
        <span v-if="zoomLevel >= 7" class="radar-zoom-hint">缩小查看雷达</span>
      </div>
    </div>
    <ChatPanel />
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
import { ref, computed, watch, onMounted, onUnmounted } from "vue";
import { ElMessage } from "element-plus";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import ChatPanel from "../components/ChatPanel.vue";
import SidePanel from "../components/SidePanel.vue";
import { personnelApi, locationApi, type Personnel, type LocationReport } from "../api";
import { settingsApi } from "../api";
import { weatherEmoji } from "../utils/weather";
import { formatTime } from "../utils/time";

const mapRef = ref<HTMLDivElement>();
const selectedReport = ref<LocationReport>();
const infoVisible = ref(false);
const wsConnected = ref(false);
const weatherUpdating = ref(false);
const lastWeatherUpdate = ref("");
const selectedVehicleTrack = ref<any>(null);
const vehicleList = ref<any[]>([]);
const forecastData = ref<any[]>([]);
const forecastLoading = ref(false);
const radarOn = ref(false);
const radarLoading = ref(false);
const autoMonitorEnabled = ref(true);
const monitorInterval = ref(600);
const radarFrames = ref<{ path: string; time: number; type: string }[]>([]);
const radarFrameIdx = ref(0);
const eqAlert = ref<{ magnitude: number; location: string; depth: number; lat: number; lng: number } | null>(null);
const radarPlaying = ref(false);
const monitorLoading = ref(false);
let radarAnimTimer: ReturnType<typeof setInterval> | null = null;
let radarInitTimer: ReturnType<typeof setTimeout> | null = null;
let eqMarker: maplibregl.Marker | null = null;
let eqTimer: ReturnType<typeof setTimeout> | null = null;
const currentBasemap = ref("street");
const zoomLevel = ref(5);

const DEFAULT_CENTER: [number, number] = [104.07, 30.67];
const BASEMAP_TILES: Record<string, string> = {
  satellite: "https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
  street: "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
  topo: "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=7&x={x}&y={y}&z={z}",
};

const personnelList = ref<Personnel[]>([]);
const locationReports = ref<LocationReport[]>([]);

let map: maplibregl.Map;
let vehicleMarkers: maplibregl.Marker[] = [];
let ws: WebSocket;
let wsReconnectDelay = 1000;
let wsDestroyed = false;
let radarToggling = false;
let radarUserEnabled = false;
const WS_MAX_RECONNECT_DELAY = 30000;

const currentRadarTime = computed(() => {
  const f = radarFrames.value[radarFrameIdx.value];
  if (!f) return "";
  return new Date(f.time * 1000).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
});

function hasWeather(w: Record<string, string> | null) {
  return w && Object.keys(w).length > 0;
}

function initMap() {
  map = new maplibregl.Map({
    container: mapRef.value!,
    style: {
      version: 8,
      sources: {
        "amap-basemap": {
          type: "raster",
          tiles: ["https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}"],
          tileSize: 256,
          maxzoom: 18,
        },
        "rainviewer-radar": {
          type: "raster",
          tiles: [""],
          tileSize: 256,
        },
        "personnel": {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        },
        "tracks": {
          type: "geojson",
          data: { type: "FeatureCollection", features: [] },
        },
      },
      layers: [
        { id: "basemap", type: "raster", source: "amap-basemap" },
        {
          id: "radar-overlay",
          type: "raster",
          source: "rainviewer-radar",
          layout: { visibility: "none" },
          paint: { "raster-opacity": 0.55 },
        },
        {
          id: "track-lines",
          type: "line",
          source: "tracks",
          paint: { "line-color": "#f56c6c", "line-width": 3 },
        },
        {
          id: "personnel-dots",
          type: "circle",
          source: "personnel",
          paint: {
            "circle-radius": ["case", ["has", "temp"], ["interpolate", ["linear"], ["get", "temp"],
              -20, 5, 0, 6, 15, 7, 30, 8, 40, 10], 4],
            "circle-color": ["case", ["has", "temp"], ["interpolate", ["linear"], ["get", "temp"],
              -20, "#1a6dd4", 0, "#409eff", 15, "#67c23a", 30, "#e6a23c", 40, "#f56c6c"], "#909399"],
            "circle-stroke-color": "#fff",
            "circle-stroke-width": 2,
          },
        },
        {
          id: "personnel-labels",
          type: "symbol",
          source: "personnel",
          layout: {
            "text-field": ["get", "label"],
            "text-offset": [0, -1.8],
            "text-size": 12,
            "text-anchor": "bottom",
          },
          paint: { "text-color": "#333", "text-halo-color": "#fff", "text-halo-width": 1.5 },
        },
      ],
    },
    center: DEFAULT_CENTER,
    zoom: 5,
    minZoom: 4,
    maxZoom: 14,
  });

  map.addControl(new maplibregl.NavigationControl(), "top-right");
  map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

  map.on("zoomend", () => {
    const z = Math.round(map.getZoom());
    zoomLevel.value = z;
    if (z >= 7 && radarOn.value && radarUserEnabled) {
      showRadarLayer(false);
      radarOn.value = false;
    } else if (z <= 6 && radarUserEnabled && !radarOn.value && radarFrames.value.length > 0) {
      showRadarLayer(true);
      radarOn.value = true;
    }
  });

  map.on("click", "personnel-dots", (e) => {
    if (!e.features?.length) return;
    const id = e.features[0].properties.id;
    const r = locationReports.value.find((x) => x.id === id);
    if (r) {
      selectedReport.value = r;
      selectedVehicleTrack.value = null;
      infoVisible.value = true;
    }
  });

}

function updatePersonnelSource() {
  if (!map.getSource("personnel")) return;
  const src = map.getSource("personnel") as maplibregl.GeoJSONSource;
  src.setData({
    type: "FeatureCollection",
    features: locationReports.value.map((r) => {
      const isCheckedIn = r.personnel?.is_checked_in;
      const wi = r.weather_info;
      let label = r.personnel?.name || "";
      if (isCheckedIn && wi?.weather) {
        const parts = [weatherEmoji(wi.weather), wi.temperature + "°"];
        if (wi.winddirection) parts.push(wi.winddirection + wi.windpower + "级");
        if (wi.humidity) parts.push(wi.humidity + "%");
        label += "\n" + parts.join(" ");
      } else if (!isCheckedIn) {
        label += "\n离线";
      }
      const tempVal = isCheckedIn && wi?.temperature != null ? parseFloat(wi.temperature) : undefined;
      return {
        type: "Feature",
        geometry: { type: "Point", coordinates: [r.longitude, r.latitude] },
        properties: { id: r.id, label, name: r.personnel?.name, temp: tempVal, checked: isCheckedIn },
      };
    }),
  });
}

function updateVehicleMarkers() {
  vehicleMarkers.forEach((m) => m.remove());
  vehicleMarkers = [];
  vehicleList.value.forEach((v) => {
    if (!v.latest_lat || !v.latest_lng) return;
    const el = document.createElement("div");
    el.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 30 30" width="22" height="22">
      <polygon points="15,2 4,26 26,26" fill="#409EFF" stroke="#fff" stroke-width="2"/>
    </svg>
    <div style="text-align:center;font-size:10px;font-weight:bold;color:#333;text-shadow:0 0 2px #fff;margin-top:-2px">${v.plate}</div>`;
    el.style.cursor = "pointer";
    el.onclick = () => fetchVehicleTrack(v.id);
    const marker = new maplibregl.Marker({ element: el, anchor: "bottom" })
      .setLngLat([v.latest_lng, v.latest_lat])
      .addTo(map);
    vehicleMarkers.push(marker);
  });
}

async function loadData() {
  try {
    const [p, l] = await Promise.all([personnelApi.list(), locationApi.list()]);
    personnelList.value = p;
    locationReports.value = l;
    updatePersonnelSource();
    await Promise.all([loadVehicles(), loadLastWeatherUpdate()]);
  } catch {
    ElMessage.error("数据加载失败，请确认后端服务已启动");
  }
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
      wsReconnectDelay = Math.min(wsReconnectDelay * 2, WS_MAX_RECONNECT_DELAY);
    }
  };
  ws.onerror = () => { wsConnected.value = false; };
  ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      if (data.type === "earthquake") {
        showEarthquakeOnMap(data.data);
        return;
      }
      ElMessage.warning(`天气告警: ${data.personnel_name} - ${data.message}`);
      loadData();
    } catch { /* malformed message, ignore */ }
  };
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

async function fetchVehicleTrack(vehicleId: number) {
  try {
    const resp = await fetch(`/api/vehicles/${vehicleId}/track?days=3`);
    const data = await resp.json();
    const trackSrc = map.getSource("tracks") as maplibregl.GeoJSONSource;
    if (data.track.length >= 2) {
      trackSrc.setData({
        type: "FeatureCollection",
        features: [{
          type: "Feature",
          geometry: {
            type: "LineString",
            coordinates: data.track.map((t: any) => [t.longitude, t.latitude]),
          },
          properties: {},
        }],
      });
      const last = data.track[data.track.length - 1];
      map.flyTo({ center: [last.longitude, last.latitude], zoom: 12, duration: 800 });
    } else {
      trackSrc.setData({ type: "FeatureCollection", features: [] });
    }
    selectedVehicleTrack.value = data;
    selectedReport.value = undefined;
    infoVisible.value = true;
  } catch { /* silent */ }
}

function clearTrack() {
  const trackSrc = map.getSource("tracks") as maplibregl.GeoJSONSource;
  trackSrc.setData({ type: "FeatureCollection", features: [] });
  selectedVehicleTrack.value = null;
  infoVisible.value = false;
}

function switchBasemap(value: string) {
  currentBasemap.value = value;
  const src = map.getSource("amap-basemap") as maplibregl.RasterTileSource;
  if (src) src.setTiles([BASEMAP_TILES[value]]);
}

function setRadarTile(path: string) {
  const radarSrc = map.getSource("rainviewer-radar") as maplibregl.RasterTileSource;
  if (!radarSrc) return;
  radarSrc.setTiles([`/rainviewer-tiles${path}/256/{z}/{x}/{y}/2/1_1.png`]);
}

function showRadarLayer(show: boolean) {
  map.setLayoutProperty("radar-overlay", "visibility", show ? "visible" : "none");
}

function startRadarAnim() {
  stopRadarAnim();
  radarPlaying.value = true;
  radarAnimTimer = setInterval(() => {
    if (radarFrameIdx.value < radarFrames.value.length - 1) {
      radarFrameIdx.value++;
    } else {
      radarFrameIdx.value = 0;
    }
    setRadarTile(radarFrames.value[radarFrameIdx.value].path);
  }, 900);
}

function stopRadarAnim() {
  if (radarAnimTimer) { clearInterval(radarAnimTimer); radarAnimTimer = null; }
  radarPlaying.value = false;
}

function seekRadarFrame(idx: number) {
  radarFrameIdx.value = idx;
  setRadarTile(radarFrames.value[idx].path);
}

function stopRadar() {
  stopRadarAnim();
  showRadarLayer(false);
  radarOn.value = false;
  radarUserEnabled = false;
  radarFrames.value = [];
  radarFrameIdx.value = 0;
}

async function toggleRadar() {
  if (radarToggling) return;
  radarToggling = true;
  radarLoading.value = true;
  try {
    if (radarOn.value || radarUserEnabled) {
      stopRadar();
      return;
    }
    const apiResp = await fetch("/api/weather/rainviewer/frames");
    if (!apiResp.ok) {
      const errText = await apiResp.text().catch(() => "");
      throw new Error(errText || `HTTP ${apiResp.status}`);
    }
    const apiData = await apiResp.json();
    if (apiData.frames?.length > 0) {
      radarFrames.value = apiData.frames;
      radarFrameIdx.value = 0;
      setRadarTile(apiData.frames[0].path);
      radarUserEnabled = true;
      if (zoomLevel.value <= 6) {
        showRadarLayer(true);
        radarOn.value = true;
      }
      startRadarAnim();
    } else {
      ElMessage.warning("RainViewer 暂无雷达数据，请稍后重试");
    }
  } catch (e: any) {
    const msg = e?.message || "请确认后端服务已启动，且网络可访问 RainViewer";
    ElMessage.error(`雷达加载失败: ${msg}`);
  } finally {
    radarLoading.value = false;
    radarToggling = false;
  }
}

async function updateAllWeather() {
  weatherUpdating.value = true;
  ElMessage.info("正在更新所有城市天气，请稍候...");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 30000);
  try {
    const resp = await fetch("/api/weather/update", {
      method: "POST",
      signal: controller.signal,
    });
    clearTimeout(timer);
    const data = await resp.json();
    if (data.status === "ok") {
      ElMessage.success(`天气已更新: ${data.cities_checked} 个城市, ${data.alerts_generated} 条告警`);
      lastWeatherUpdate.value = data.fetched_at;
      try { await loadData(); } catch { /* data refresh failed after weather update, non-critical */ }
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

async function loadLastWeatherUpdate() {
  try {
    const resp = await fetch("/api/weather/last-update");
    const data = await resp.json();
    if (data.last_update) lastWeatherUpdate.value = data.last_update;
  } catch { /* silent */ }
}

async function loadMonitorSettings() {
  try {
    const data = await settingsApi.getMonitor();
    autoMonitorEnabled.value = data.enable_auto_monitor;
    monitorInterval.value = data.weather_monitor_interval;
  } catch { /* silent */ }
}

async function toggleAutoMonitor(val: boolean) {
  monitorLoading.value = true;
  try {
    await settingsApi.updateMonitor({ enable_auto_monitor: val });
    ElMessage.success(val ? "已开启自动监控" : "已关闭自动监控");
  } catch {
    autoMonitorEnabled.value = !val;
  } finally {
    monitorLoading.value = false;
  }
}

async function updateMonitorInterval(val: number) {
  monitorLoading.value = true;
  try {
    await settingsApi.updateMonitor({ weather_monitor_interval: val });
    ElMessage.success(`监控间隔已更新为 ${Math.round(val / 60)} 分钟`);
  } catch {
    // revert on error
  } finally {
    monitorLoading.value = false;
  }
}

function formatUpdateTime(ts: string): string {
  return formatTime(ts);
}

function onFlyToPersonnel(p: any) {
  if (!map) return;
  const report = locationReports.value.find((r) => r.personnel_id === p.id);
  if (report) {
    map.flyTo({ center: [report.longitude, report.latitude], zoom: 14, duration: 800 });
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

const lastForecastCity = ref("");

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

function showEarthquakeOnMap(data: any) {
  const mag = parseFloat(data.Magnitude);
  const lat = parseFloat(data.Latitude);
  const lng = parseFloat(data.Longitude);
  const depth = parseInt(data.Depth);
  const location = data.HypoCenter || "";

  if (eqMarker) eqMarker.remove();
  if (eqTimer) { clearTimeout(eqTimer); eqTimer = null; }

  let mc = "mag-low";
  if (mag >= 7) mc = "mag-7";
  else if (mag >= 6) mc = "mag-6";
  else if (mag >= 5) mc = "mag-5";
  else if (mag >= 4) mc = "mag-4";

  const el = document.createElement("div");
  el.className = `eq-marker ${mc}`;
  el.innerHTML = `<div class="eq-marker-dot"></div><div class="eq-marker-ring"></div><div class="eq-marker-ring eq-marker-ring2"></div>`;

  eqMarker = new maplibregl.Marker({ element: el, anchor: "center" })
    .setLngLat([lng, lat])
    .addTo(map);

  eqAlert.value = { magnitude: mag, location, depth, lat, lng };
  ElMessage.warning(`地震预警: M${mag.toFixed(1)} ${location} (深度${depth}km)`);

  eqTimer = setTimeout(() => { dismissEqAlert(); }, 20000);
}

function dismissEqAlert() {
  if (eqMarker) { eqMarker.remove(); eqMarker = null; }
  if (eqTimer) { clearTimeout(eqTimer); eqTimer = null; }
  eqAlert.value = null;
}

function onEqNotifClick() {
  if (eqAlert.value) {
    map.flyTo({ center: [eqAlert.value.lng, eqAlert.value.lat], zoom: 8, duration: 800 });
  }
}

async function testEarthquake() {
  const scenarios = [
    { Magnitude: "6.8", HypoCenter: "四川泸定", Latitude: "29.6", Longitude: "102.1", Depth: "16", EventID: "TEST001" },
    { Magnitude: "5.2", HypoCenter: "云南大理", Latitude: "25.6", Longitude: "100.3", Depth: "10", EventID: "TEST002" },
    { Magnitude: "4.3", HypoCenter: "甘肃兰州", Latitude: "36.1", Longitude: "103.8", Depth: "8", EventID: "TEST003" },
    { Magnitude: "7.1", HypoCenter: "台湾花莲", Latitude: "23.9", Longitude: "121.6", Depth: "20", EventID: "TEST004" },
    { Magnitude: "3.5", HypoCenter: "北京昌平", Latitude: "40.2", Longitude: "116.2", Depth: "5", EventID: "TEST005" },
  ];
  const eq = { ...scenarios[Math.floor(Math.random() * scenarios.length)] };
  eq.EventID = "TEST_" + Date.now();
  showEarthquakeOnMap(eq);
  try {
    await fetch("/api/earthquakes/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(eq),
    });
  } catch {}
}

watch(infoVisible, (v) => { if (!v) { lastForecastCity.value = ""; forecastData.value = []; } });
onMounted(() => { initMap(); loadData(); loadMonitorSettings(); connectWs(); radarInitTimer = setTimeout(toggleRadar, 1500); });
onUnmounted(() => {
  wsDestroyed = true;
  ws?.close();
  stopRadarAnim();
  if (radarInitTimer) { clearTimeout(radarInitTimer); radarInitTimer = null; }
  if (eqMarker) { eqMarker.remove(); eqMarker = null; }
  if (eqTimer) { clearTimeout(eqTimer); eqTimer = null; }
  map?.remove();
});
</script>

<style scoped>
.map-page { height: 100%; display: flex; flex-direction: column; position: relative; }
.map-controls {
  padding: 10px 20px;
  background: rgba(255,255,255,0.95);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid #e8e8e8;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-shrink: 0;
  z-index: 10;
  box-shadow: 0 2px 8px rgba(0,0,0,0.06);
}
.controls-left { display: flex; align-items: center; gap: 10px; }
.controls-right { display: flex; align-items: center; gap: 12px; }
.stats-text { font-size: 13px; color: #909399; }
.map-container { flex: 1; min-height: 0; position: relative; }
.basemap-group { margin-right: 4px; }
.zoom-label {
  position: absolute;
  bottom: 44px;
  left: 10px;
  z-index: 20;
  background: rgba(0, 0, 0, 0.65);
  color: #fff;
  padding: 2px 8px;
  border-radius: 4px;
  font-size: 12px;
  font-weight: 600;
  pointer-events: none;
}
.temp-legend {
  position: absolute;
  bottom: 110px;
  right: 10px;
  z-index: 20;
  background: rgba(255,255,255,0.9);
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 11px;
  pointer-events: none;
}
.temp-legend .legend-title { font-weight: 600; margin-bottom: 4px; color: #333; }
.temp-legend .legend-bar {
  width: 140px; height: 8px;
  border-radius: 4px;
  background: linear-gradient(to right, #1a6dd4, #409eff, #67c23a, #e6a23c, #f56c6c);
}
.temp-legend .legend-labels { display: flex; justify-content: space-between; margin-top: 2px; color: #666; }
.radar-bar {
  position: absolute;
  bottom: 10px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 20;
  background: rgba(25, 28, 36, 0.92);
  backdrop-filter: blur(10px);
  border-radius: 8px;
  border: 1px solid rgba(255,255,255,0.12);
  padding: 6px 14px;
  display: flex;
  align-items: center;
  gap: 10px;
  box-shadow: 0 2px 12px rgba(0,0,0,0.4);
}
.radar-bar :deep(.el-button--small.is-circle) { width: 28px; height: 28px; }
.radar-slider { width: 160px; }
.radar-frame-label {
  color: rgba(255,255,255,0.7); font-size: 12px; font-weight: 600; min-width: 40px; text-align: center;
}
.radar-time-label { color: rgba(255,255,255,0.5); font-size: 11px; min-width: 60px; }
.radar-zoom-hint { color: #e6a23c; font-size: 11px; margin-left: 4px; }
.eq-notification {
  position: absolute;
  top: 12px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 30;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 18px;
  background: rgba(255, 77, 79, 0.92);
  backdrop-filter: blur(8px);
  color: #fff;
  border-radius: 8px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: 0 4px 16px rgba(255, 77, 79, 0.4);
  animation: eq-notif-in 0.3s ease;
}
.eq-notif-icon { font-size: 18px; }
.eq-notif-text { max-width: 360px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.eq-notif-close {
  font-size: 16px;
  cursor: pointer;
  padding: 0 4px;
  opacity: 0.7;
}
.eq-notif-close:hover { opacity: 1; }
@keyframes eq-notif-in {
  from { opacity: 0; transform: translateX(-50%) translateY(-20px); }
  to { opacity: 1; transform: translateX(-50%) translateY(0); }
}
.weather-hero {
  display: flex; align-items: center; gap: 10px; padding: 10px 0;
  border-bottom: 1px solid #ebeef5; margin-bottom: 10px;
}
.weather-emoji-lg { font-size: 36px; }
.weather-temp-lg { font-size: 28px; font-weight: 700; color: #303133; }
.weather-desc { font-size: 14px; color: #909399; }
.forecast-list { display: flex; flex-direction: column; gap: 4px; }
.forecast-day {
  display: flex; align-items: center; gap: 8px; padding: 4px 8px;
  border-radius: 6px; background: #f5f7fa; font-size: 12px;
}
.fc-date { color: #909399; min-width: 45px; }
.fc-icon { font-size: 16px; }
.fc-temp { color: #e6a23c; font-weight: 600; min-width: 70px; }
.fc-desc { color: #606266; }
</style>

<style>
.maplibregl-popup-content { border-radius: 8px; padding: 12px; font-size: 13px; }

.eq-marker {
  width: 40px;
  height: 40px;
  position: relative;
  pointer-events: none;
}
.eq-marker-dot {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 10px;
  height: 10px;
  border-radius: 50%;
  z-index: 2;
}
.eq-marker-ring {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 2px solid;
  animation: eq-pulse 2s ease-out infinite;
}
.eq-marker-ring2 {
  animation-delay: 0.7s;
  width: 26px;
  height: 26px;
}

@keyframes eq-pulse {
  0% { transform: translate(-50%, -50%) scale(0.4); opacity: 1; }
  100% { transform: translate(-50%, -50%) scale(2.8); opacity: 0; }
}

.eq-marker.mag-7 .eq-marker-dot { background: #8b0000; }
.eq-marker.mag-7 .eq-marker-ring { border-color: #8b0000; }
.eq-marker.mag-6 .eq-marker-dot { background: #f56c6c; }
.eq-marker.mag-6 .eq-marker-ring { border-color: #f56c6c; }
.eq-marker.mag-5 .eq-marker-dot { background: #e6a23c; }
.eq-marker.mag-5 .eq-marker-ring { border-color: #e6a23c; }
.eq-marker.mag-4 .eq-marker-dot { background: #409eff; }
.eq-marker.mag-4 .eq-marker-ring { border-color: #409eff; }
.eq-marker.mag-low .eq-marker-dot { background: #909399; }
.eq-marker.mag-low .eq-marker-ring { border-color: #909399; }
</style>
