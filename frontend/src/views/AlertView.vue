<template>
  <div class="page">
    <h2 style="padding:16px;margin:0">天气告警记录</h2>
    <el-table :data="list" border stripe style="width:100%">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="personnel_id" label="人员ID" width="80" />
      <el-table-column prop="level" label="级别" width="90">
        <template #default="{ row }">
          <el-tag :type="row.level === 'extreme' ? 'danger' : row.level === 'severe' ? 'warning' : 'info'">{{ row.level }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="message" label="告警信息" min-width="250" />
      <el-table-column prop="temperature_change" label="温度变化" width="180" />
      <el-table-column prop="weather_change" label="天气变化" width="140" />
      <el-table-column prop="sent_sms" label="已发短信" width="90">
        <template #default="{ row }">
          <el-tag :type="row.sent_sms ? 'success' : 'info'">{{ row.sent_sms ? '是' : '否' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="时间" width="180" />
    </el-table>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { alertApi, type WeatherAlert } from "../api";

const list = ref<WeatherAlert[]>([]);
let refreshTimer: ReturnType<typeof setInterval>;

async function loadAlerts() {
  list.value = await alertApi.list();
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
</style>
