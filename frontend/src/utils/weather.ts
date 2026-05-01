export function weatherEmoji(w: string): string {
  if (!w) return "🌤";
  if (w.includes("晴")) return "☀️";
  if (w.includes("云")) return "⛅";
  if (w.includes("阴")) return "☁️";
  if (w.includes("雨")) return "🌧";
  if (w.includes("雪")) return "❄️";
  if (w.includes("雾") || w.includes("霾")) return "🌫";
  if (w.includes("风")) return "🌬";
  return "🌤";
}
