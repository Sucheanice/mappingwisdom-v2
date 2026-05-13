import axios, { type AxiosError } from "axios";
import { ElMessage } from "element-plus";

const api = axios.create({ baseURL: "/api" });

api.interceptors.response.use(
  (response) => response,
  (error: AxiosError<{ detail: string }>) => {
    const message = error.response?.data?.detail || "网络请求失败，请稍后重试";
    ElMessage.error(message);
    return Promise.reject(error);
  }
);

export interface Personnel {
  id: number; name: string; phone: string; avatar: string; is_checked_in: boolean; created_at: string;
}

export interface LocationReport {
  id: number; personnel_id: number; address: string; latitude: number;
  longitude: number; city: string; weather_info: Record<string, string>;
  created_at: string; personnel: Personnel;
}

export interface WeatherAlert {
  id: number; personnel_id: number | null; personnel_name: string; location_report_id: number | null;
  alert_type: string; earthquake_event_id: number | null;
  level: string; temperature_change: string; weather_change: string;
  message: string; sent_sms: boolean; created_at: string;
}

export const personnelApi = {
  list: () => api.get<Personnel[]>("/personnel").then((r) => r.data),
  create: (data: Omit<Personnel, "id" | "created_at">) => api.post<Personnel>("/personnel", data).then((r) => r.data),
  update: (id: number, data: Omit<Personnel, "id" | "created_at">) => api.put<Personnel>(`/personnel/${id}`, data).then((r) => r.data),
  delete: (id: number) => api.delete(`/personnel/${id}`),
};

export const locationApi = {
  list: (personnelId?: number) => api.get<LocationReport[]>("/locations", { params: { personnel_id: personnelId } }).then((r) => r.data),
  create: (data: { personnel_id: number; address: string }) => api.post<LocationReport>("/locations", data).then((r) => r.data),
  checkWeather: (personnelId: number) => api.get("/locations/weather", { params: { personnel_id: personnelId } }).then((r) => r.data),
  delete: (id: number) => api.delete(`/locations/${id}`),
};

export interface PaginatedAlerts {
  items: WeatherAlert[];
  total: number;
  page: number;
  page_size: number;
}

export const alertApi = {
  list: (params: { page?: number; page_size?: number } = {}) =>
    api.get<PaginatedAlerts>("/alerts", { params }).then((r) => r.data),
};

export interface MonitorSettings {
  enable_auto_monitor: boolean;
  weather_monitor_interval: number;
}

export const settingsApi = {
  getMonitor: () => api.get<MonitorSettings>("/settings/monitor").then((r) => r.data),
  updateMonitor: (data: Partial<MonitorSettings>) =>
    api.put<MonitorSettings>("/settings/monitor", data).then((r) => r.data),
};

export default api;
