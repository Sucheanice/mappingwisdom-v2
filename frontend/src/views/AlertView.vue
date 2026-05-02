<template>
  <div class="page">
    <h2 style="padding:16px;margin:0">预警记录</h2>
    <el-table :data="list" border stripe style="width:100%">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column label="类型" width="80" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.alert_type === 'earthquake'" type="danger" size="small" effect="plain">地震</el-tag>
          <el-tag v-else type="info" size="small" effect="plain">天气</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="级别" width="80" align="center">
        <template #default="{ row }">
          <el-tag :type="levelTag(row.level)" size="small">{{ levelLabel(row.level) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="personnel_name" label="人员" width="100" align="center" />
      <el-table-column prop="message" label="预警信息" min-width="260" show-overflow-tooltip />
      <el-table-column prop="temperature_change" label="温度变化" width="150" />
      <el-table-column prop="weather_change" label="天气变化" width="130" />
      <el-table-column prop="sent_sms" label="短信" width="70" align="center">
        <template #default="{ row }">
          <el-tag :type="row.sent_sms ? 'success' : 'info'" size="small">{{ row.sent_sms ? '是' : '否' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="时间" width="170">
        <template #default="{ row }">{{ formatTime(row.created_at) }}</template>
      </el-table-column>
    </el-table>
    <div class="pagination-wrap">
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :total="total"
        :page-sizes="[10, 20, 50]"
        layout="total, sizes, prev, pager, next"
        background
        @current-change="loadAlerts"
        @size-change="loadAlerts"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { alertApi, type WeatherAlert } from "../api";
import { formatTime } from "../utils/time";

const list = ref<WeatherAlert[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
let refreshTimer: ReturnType<typeof setInterval>;

function levelTag(level: string) {
  if (level === "extreme") return "danger";
  if (level === "severe") return "warning";
  return "info";
}
function levelLabel(level: string) {
  if (level === "extreme") return "极端";
  if (level === "severe") return "严重";
  if (level === "normal") return "普通";
  return "提示";
}

async function loadAlerts() {
  const res = await alertApi.list({ page: page.value, page_size: pageSize.value });
  list.value = res.items;
  total.value = res.total;
}

onMounted(() => {
  loadAlerts();
  refreshTimer = setInterval(loadAlerts, 30000);
});

onUnmounted(() => {
  clearInterval(refreshTimer);
});
</script>

<style scoped>
.page { padding: 16px; }
.pagination-wrap { display: flex; justify-content: flex-end; padding: 16px 0 0; }
</style>
