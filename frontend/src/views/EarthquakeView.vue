<template>
  <div class="page">
    <div class="page-header">
      <h2>地震监测</h2>
      <el-tag v-if="eqConnected" type="success" size="small">实时监听中</el-tag>
      <el-tag v-else type="info" size="small">离线</el-tag>
    </div>

    <div class="stats-row" v-if="stats">
      <div class="stat-card">
        <div class="stat-value">{{ stats.total.toLocaleString() }}</div>
        <div class="stat-label">历史记录</div>
      </div>
      <div class="stat-card">
        <div class="stat-value mag">{{ stats.max_magnitude?.magnitude }}</div>
        <div class="stat-label">最大震级</div>
        <div class="stat-detail">{{ stats.max_magnitude?.location }}</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ stats.latest?.magnitude }}</div>
        <div class="stat-label">最新震级</div>
        <div class="stat-detail">{{ stats.latest?.location }}</div>
        <div class="stat-time">{{ formatDateTime(stats.latest?.time) }}</div>
      </div>
    </div>

    <div class="filter-bar">
      <el-input v-model="filters.keyword" placeholder="搜索区域..." clearable style="width:180px" @clear="search" @keyup.enter="search" />
      <el-input-number v-model="filters.magFrom" :min="0" :max="10" :step="0.5" placeholder="震级 ≥" style="width:120px" @change="search" />
      <span class="filter-sep">~</span>
      <el-input-number v-model="filters.magTo" :min="0" :max="10" :step="0.5" placeholder="震级 ≤" style="width:120px" @change="search" />
      <el-date-picker
        v-model="filters.dateRange"
        type="daterange"
        range-separator="至"
        start-placeholder="开始"
        end-placeholder="结束"
        format="YYYY-MM-DD"
        value-format="YYYY-MM-DD"
        style="width:260px"
        @change="onDateChange"
      />
      <el-select v-model="filters.sort" style="width:120px" @change="search">
        <el-option label="时间降序" value="time_desc" />
        <el-option label="时间升序" value="time_asc" />
        <el-option label="震级降序" value="mag_desc" />
        <el-option label="震级升序" value="mag_asc" />
      </el-select>
      <el-button type="primary" @click="search">搜索</el-button>
      <el-button @click="resetFilters">重置</el-button>
    </div>

    <el-table :data="items" border stripe style="width:100%" v-loading="loading">
      <el-table-column type="index" label="序号" width="70" />
      <el-table-column prop="origin_time" label="发震时刻" width="175" sortable="custom">
        <template #default="{ row }">{{ formatDateTime(row.origin_time) }}</template>
      </el-table-column>
      <el-table-column prop="magnitude" label="震级" width="90" align="center" sortable="custom">
        <template #default="{ row }">
          <span class="mag-badge" :class="magClass(row.magnitude)">{{ row.magnitude.toFixed(1) }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="depth" label="深度(km)" width="90" align="center" />
      <el-table-column prop="hypo_center" label="震中位置" min-width="200" show-overflow-tooltip />
      <el-table-column label="坐标" width="170">
        <template #default="{ row }">
          {{ row.latitude.toFixed(3) }}, {{ row.longitude.toFixed(3) }}
        </template>
      </el-table-column>
      <el-table-column prop="max_intensity" label="烈度" width="70" align="center">
        <template #default="{ row }">{{ row.max_intensity.toFixed(1) }}</template>
      </el-table-column>
      <el-table-column prop="source" label="来源" width="70" align="center">
        <template #default="{ row }">
          <el-tag :type="row.source === 'WOLFX' ? 'success' : ''" size="small">{{ row.source }}</el-tag>
        </template>
      </el-table-column>
    </el-table>

    <div class="pagination-row" v-if="total > pageSize">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="total"
        layout="prev, pager, next, total, jumper"
        @current-change="loadData"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, reactive } from "vue";
import { ElMessage } from "element-plus";
import { formatDateTime } from "../utils/time";

interface EqItem {
  id: number;
  origin_time: string;
  hypo_center: string;
  latitude: number;
  longitude: number;
  magnitude: number;
  depth: number;
  max_intensity: number;
  source: string;
}

interface EqStats {
  total: number;
  max_magnitude: { magnitude: number; location: string; time: string } | null;
  latest: { magnitude: number; location: string; time: string } | null;
}

const items = ref<EqItem[]>([]);
const total = ref(0);
const loading = ref(false);
const page = ref(1);
const pageSize = ref(20);
const stats = ref<EqStats | null>(null);
const eqConnected = ref(false);

const filters = reactive({
  keyword: "",
  magFrom: undefined as number | undefined,
  magTo: undefined as number | undefined,
  dateRange: null as [string, string] | null,
  sort: "time_desc",
});

let ws: WebSocket;
let wsDestroyed = false;

async function loadData() {
  loading.value = true;
  try {
    const params = new URLSearchParams();
    params.set("page", String(page.value));
    params.set("page_size", String(pageSize.value));
    params.set("sort", filters.sort);
    if (filters.keyword) params.set("keyword", filters.keyword);
    if (filters.magFrom != null && filters.magFrom > 0) params.set("mag_min", String(filters.magFrom));
    if (filters.magTo != null && filters.magTo > 0) params.set("mag_max", String(filters.magTo));
    if (filters.dateRange) {
      params.set("date_from", filters.dateRange[0]);
      params.set("date_to", filters.dateRange[1]);
    }

    const resp = await fetch(`/api/earthquakes?${params}`);
    if (resp.ok) {
      const data = await resp.json();
      items.value = data.items;
      total.value = data.total;
    }
  } catch { /* silent */ } finally {
    loading.value = false;
  }
}

async function loadStats() {
  try {
    const resp = await fetch("/api/earthquakes/stats");
    if (resp.ok) stats.value = await resp.json();
  } catch { /* silent */ }
}

function search() {
  page.value = 1;
  loadData();
}

function onDateChange(val: [string, string] | null) {
  if (val && val[0] > val[1]) {
    filters.dateRange = null;
    ElMessage.warning("开始日期不能晚于结束日期");
  } else {
    search();
  }
}

function resetFilters() {
  filters.keyword = "";
  filters.magFrom = undefined;
  filters.magTo = undefined;
  filters.dateRange = null;
  filters.sort = "time_desc";
  search();
}

function magClass(m: number): string {
  if (m >= 7) return "mag-7";
  if (m >= 6) return "mag-6";
  if (m >= 5) return "mag-5";
  if (m >= 4) return "mag-4";
  return "mag-low";
}

function connectWs() {
  if (wsDestroyed) return;
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${protocol}//${location.host}/ws/alerts`);
  ws.onopen = () => { eqConnected.value = true; };
  ws.onclose = () => {
    eqConnected.value = false;
    if (!wsDestroyed) setTimeout(connectWs, 3000);
  };
  ws.onerror = () => { eqConnected.value = false; };
  ws.onmessage = (e) => {
    try {
      const data = JSON.parse(e.data);
      if (data.type === "earthquake") {
        const eq = data.data;
        ElMessage({
          message: `地震预警: M${eq.Magnitude} ${eq.HypoCenter} (深度${eq.Depth}km)`,
          type: "warning",
          duration: 8000,
        });
        loadData();
        loadStats();
      }
    } catch { /* malformed */ }
  };
}

onMounted(() => {
  loadData();
  loadStats();
  connectWs();
});

onUnmounted(() => {
  wsDestroyed = true;
  ws?.close();
});
</script>

<style scoped>
.page { padding: 20px; }
.page-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 16px;
}
.page-header h2 {
  margin: 0;
  font-size: 20px;
  color: #303133;
}
.stats-row {
  display: flex;
  gap: 16px;
  margin-bottom: 20px;
}
.stat-card {
  background: #f5f7fa;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
  padding: 12px 18px;
  flex: 1;
  max-width: 200px;
}
.stat-value {
  font-size: 26px;
  font-weight: 700;
  color: #409eff;
}
.stat-value.mag { color: #e6a23c; }
.stat-label {
  font-size: 12px;
  color: #909399;
  margin-top: 2px;
}
.stat-detail {
  font-size: 12px;
  color: #606266;
  margin-top: 2px;
}
.stat-time {
  font-size: 11px;
  color: #c0c4cc;
  margin-top: 2px;
}
.filter-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
  flex-wrap: wrap;
}
.filter-sep {
  color: #909399;
  font-size: 14px;
}
.mag-badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  color: #fff;
  font-weight: 700;
  font-size: 13px;
}
.mag-7 { background: #8b0000; }
.mag-6 { background: #f56c6c; }
.mag-5 { background: #e6a23c; }
.mag-4 { background: #409eff; }
.mag-low { background: #909399; }
.pagination-row {
  display: flex;
  justify-content: center;
  margin-top: 16px;
  padding-bottom: 20px;
}
</style>
