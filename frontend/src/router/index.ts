import { createRouter, createWebHistory } from "vue-router";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", redirect: "/map" },
    { path: "/map", name: "map", component: () => import("../views/MapView.vue") },
    { path: "/personnel", name: "personnel", component: () => import("../views/PersonnelView.vue") },
    { path: "/alerts", name: "alerts", component: () => import("../views/AlertView.vue") },
    { path: "/dashboard", name: "dashboard", component: () => import("../views/DashboardView.vue") },
    { path: "/windy", name: "windy", component: () => import("../views/WindyView.vue") },
    { path: "/earthquakes", name: "earthquakes", component: () => import("../views/EarthquakeView.vue") },
  ],
});

export default router;
