<template>
  <div id="app-layout">
    <el-container class="app-container">
      <el-header class="app-header">
        <div class="header-left">
          <span class="logo-icon">&#x1F30D;</span>
          <span class="logo-text">MappingWisdom</span>
        </div>
        <el-menu
          mode="horizontal"
          :default-active="route.path"
          router
          :ellipsis="false"
          class="header-menu"
          @select="handleSelect"
        >
          <el-menu-item index="/map">
            <span>&#x1F5FA;</span> 地图监控
          </el-menu-item>
          <el-menu-item index="/personnel">
            <span>&#x1F465;</span> 人员管理
          </el-menu-item>
          <el-menu-item index="/alerts">
            <span>&#x26A0;</span> 预警记录
          </el-menu-item>
          <el-menu-item index="/dashboard">
            <span>&#x1F4CA;</span> 仪表盘
          </el-menu-item>
          <el-menu-item index="/windy">
            <span>&#x1F32C;</span> Windy
          </el-menu-item>
          <el-menu-item index="/earthquakes">
            <span>&#x1F30B;</span> 地震监测
          </el-menu-item>
        </el-menu>
      </el-header>
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </div>
</template>

<script setup lang="ts">
import { useRoute } from "vue-router";
const route = useRoute();
function handleSelect() {}
</script>

<style>
* { margin: 0; padding: 0; box-sizing: border-box; }
html, body, #app { height: 100%; overflow: hidden; }
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif; }
</style>

<style scoped>
.app-container { height: 100%; }
.app-header {
  display: flex;
  align-items: center;
  padding: 0 24px;
  background: linear-gradient(135deg, #1a1a2e 0%, #16213e 100%);
  box-shadow: 0 2px 12px rgba(0,0,0,0.15);
  z-index: 100;
}
.header-left { display: flex; align-items: center; gap: 8px; }
.logo-icon { font-size: 24px; }
.logo-text { color: #fff; font-size: 18px; font-weight: 700; letter-spacing: 1px; }
.header-menu {
  margin-left: 40px;
  background: transparent !important;
  border-bottom: none !important;
}
.header-menu .el-menu-item {
  color: rgba(255,255,255,0.7) !important;
  border-bottom: 2px solid transparent !important;
  font-weight: 500;
}
.header-menu .el-menu-item:hover {
  color: #fff !important;
  background: rgba(255,255,255,0.08) !important;
}
.header-menu .el-menu-item.is-active {
  color: #409eff !important;
  border-bottom-color: #409eff !important;
}
.app-main { padding: 0; height: calc(100vh - 60px); overflow: auto; }
</style>
