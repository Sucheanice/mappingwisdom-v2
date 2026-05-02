<template>
  <div class="chat-panel" :class="{ collapsed }">
    <div class="chat-header" @click="collapsed = !collapsed">
      <span class="chat-header-title" v-show="!collapsed">AI 预警助手</span>
      <span class="chat-toggle-icon">{{ collapsed ? '▶' : '◀' }}</span>
    </div>
    <div v-show="!collapsed" class="chat-body">
      <div ref="msgListRef" class="chat-messages">
        <div v-if="messages.length === 0" class="chat-empty">
          <p>&#x1F916; 你好！我是智能助手，可以查询人员位置、天气、告警和地震信息</p>
        </div>
        <div v-for="(m, i) in messages" :key="i" class="chat-msg" :class="m.role">
          <div class="msg-avatar">{{ m.role === 'user' ? '&#x1F464;' : '&#x1F916;' }}</div>
          <div class="msg-content">
            <div class="msg-text">{{ m.text }}</div>
            <div class="msg-time">{{ m.time }}</div>
          </div>
        </div>
        <div v-if="streaming" class="chat-msg assistant streaming">
          <div class="msg-avatar">&#x1F916;</div>
          <div class="msg-content">
            <div class="msg-text">{{ streamingText }}<span class="cursor-blink">|</span></div>
          </div>
        </div>
        <div v-if="suggestions.length > 0" class="chat-suggestions">
          <span
            v-for="s in suggestions"
            :key="s"
            class="suggestion-chip"
            @click="sendSuggestion(s)"
          >{{ s }}</span>
        </div>
      </div>
      <div class="chat-input-area">
        <el-input
          v-model="input"
          placeholder="输入问题..."
          :disabled="streaming"
          @keyup.enter="sendMessage"
        >
          <template #suffix>
            <el-button :icon="'Promotion'" text size="small" :disabled="!input.trim() || streaming" @click="sendMessage" />
          </template>
        </el-input>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, nextTick, watch, onMounted, onUnmounted } from "vue";

interface ChatMessage {
  role: "user" | "assistant" | "system";
  text: string;
  time: string;
}

const collapsed = ref(false);
const input = ref("");
const messages = ref<ChatMessage[]>([]);
const streaming = ref(false);
const streamingText = ref("");
const suggestions = ref<string[]>([]);
const msgListRef = ref<HTMLDivElement>();

const INITIAL_SUGGESTIONS = [
  "人员分布统计",
  "查询最近的天气告警",
  "张伟在哪里",
  "最近有地震吗",
];

const FOLLOWUP_MAP: Record<string, string[]> = {
  query_location_stats: ["查询人员位置", "今天有多少告警", "成都的天气怎么样"],
  query_personnel_locations: ["人员分布统计", "查询天气告警", "风险分析"],
  query_weather_current: ["查询告警记录", "人员分布统计", "查看人员位置"],
  query_weather_alerts: ["人员分布统计", "风险分析", "查询天气"],
  query_personnel_list: ["查询人员位置", "风险分析", "人员分布统计"],
  analyze_risk: ["查询位置", "查询天气", "查询告警"],
  chat: ["人员分布统计", "查询告警", "查询天气"],
};

function setSuggestions(funcName: string) {
  suggestions.value = FOLLOWUP_MAP[funcName] || INITIAL_SUGGESTIONS;
}

function sendSuggestion(text: string) {
  if (streaming.value) return;
  input.value = text;
  sendMessage();
}

function now() {
  return new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" });
}

async function scrollBottom() {
  await nextTick();
  if (msgListRef.value) {
    msgListRef.value.scrollTop = msgListRef.value.scrollHeight;
  }
}

async function sendMessage() {
  const text = input.value.trim();
  if (!text || streaming.value) return;
  input.value = "";
  messages.value.push({ role: "user", text, time: now() });
  await scrollBottom();

  streaming.value = true;
  streamingText.value = "";
  suggestions.value = [];
  let funcHint = "";

  try {
    const response = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text }),
    });

    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }

    const reader = response.body?.getReader();
    if (!reader) throw new Error("No reader");

    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() || "";

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          try {
            const data = JSON.parse(line.slice(6));
            if (data.status === "thinking" && data.text) {
              streamingText.value = data.text;
              if (data.text === "正在查询数据...") {
                funcHint = "fn";
              }
            } else if (data.status === "streaming" && data.text) {
              streamingText.value += data.text;
              await scrollBottom();
            } else if (data.status === "streaming") {
              streamingText.value = "";
            } else if (data.status === "done") {
              if (data.text) {
                messages.value.push({ role: "assistant", text: data.text, time: now() });
                setSuggestions("chat");
              } else if (streamingText.value) {
                messages.value.push({ role: "assistant", text: streamingText.value, time: now() });
                if (funcHint) {
                  setSuggestions(guessFunction(text));
                } else {
                  setSuggestions("chat");
                }
              }
              streamingText.value = "";
              funcHint = "";
            }
          } catch {}
        }
      }
    }
  } catch (_e) {
    messages.value.push({ role: "assistant", text: "抱歉，AI 服务暂不可用，请稍后重试。", time: now() });
    streamingText.value = "";
  } finally {
    streaming.value = false;
    await scrollBottom();
  }
}

watch(collapsed, async (v) => {
  if (!v) await scrollBottom();
});

function guessFunction(question: string): string {
  const map: Record<string, string> = {
    "分布": "query_location_stats",
    "统计": "query_location_stats",
    "位置": "query_personnel_locations",
    "在哪": "query_personnel_locations",
    "天气": "query_weather_current",
    "告警": "query_weather_alerts",
    "列表": "query_personnel_list",
    "名单": "query_personnel_list",
    "风险": "analyze_risk",
    "分析": "analyze_risk",
  };
  for (const [kw, fn] of Object.entries(map)) {
    if (question.includes(kw)) return fn;
  }
  return "chat";
}

let ws: WebSocket | null = null;

function connectEarthquakeWS() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  const url = `${protocol}//${location.host}/ws/alerts`;
  ws = new WebSocket(url);
  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data);
      if (data.type === "earthquake_chat" && data.text) {
        messages.value.push({ role: "system", text: data.text, time: now() });
        scrollBottom();
      }
    } catch {}
  };
  ws.onclose = () => {
    setTimeout(connectEarthquakeWS, 5000);
  };
}

onMounted(() => {
  connectEarthquakeWS();
});

onUnmounted(() => {
  if (ws) {
    ws.onclose = null;
    ws.close();
  }
});

suggestions.value = INITIAL_SUGGESTIONS;
</script>

<style scoped>
.chat-panel {
  position: absolute;
  right: 12px;
  bottom: 70px;
  width: 380px;
  max-height: calc(100% - 60px);
  background: #fff;
  border-radius: 10px;
  box-shadow: 0 4px 24px rgba(0, 0, 0, 0.12);
  display: flex;
  flex-direction: column;
  z-index: 20;
  overflow: hidden;
  transition: width 0.2s;
}
.chat-panel.collapsed { width: 38px; }
.chat-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 16px;
  background: linear-gradient(135deg, #1a1a2e, #16213e);
  color: #fff;
  cursor: pointer;
  user-select: none;
  flex-shrink: 0;
}
.chat-header-title { font-size: 14px; font-weight: 600; }
.chat-toggle-icon { font-size: 12px; color: rgba(255,255,255,0.7); flex-shrink: 0; cursor: pointer; }
.chat-body { display: flex; flex-direction: column; flex: 1; min-height: 0; }
.chat-messages { flex: 1; overflow-y: auto; padding: 12px; max-height: 440px; }
.chat-messages::-webkit-scrollbar { width: 4px; }
.chat-messages::-webkit-scrollbar-thumb { background: #ddd; border-radius: 2px; }
.chat-empty { text-align: center; color: #909399; padding: 16px 0; font-size: 13px; }
.chat-empty p { margin: 4px 0; }
.chat-msg { display: flex; gap: 8px; margin-bottom: 12px; align-items: flex-start; }
.chat-msg.user { flex-direction: row-reverse; }
.msg-avatar { font-size: 20px; flex-shrink: 0; }
.msg-content { max-width: 260px; }
.chat-msg.user .msg-content { text-align: right; }
.msg-text {
  display: inline-block;
  padding: 8px 12px;
  border-radius: 10px;
  font-size: 13px;
  line-height: 1.5;
  word-break: break-word;
  white-space: pre-wrap;
}
.chat-msg.user .msg-text {
  background: #409eff;
  color: #fff;
  border-bottom-right-radius: 4px;
}
.chat-msg.assistant .msg-text {
  background: #f0f2f5;
  color: #333;
  border-bottom-left-radius: 4px;
}
.chat-msg.system {
  justify-content: center;
}
.chat-msg.system .msg-text {
  background: #fef0f0;
  color: #c45656;
  border-radius: 8px;
  font-size: 12px;
  max-width: 320px;
  text-align: center;
}
.chat-msg.system .msg-avatar {
  display: none;
}
.msg-time { font-size: 11px; color: #c0c4cc; margin-top: 2px; }
.chat-msg.streaming .msg-text { background: #f5f7fa; }
.cursor-blink { animation: blink 0.8s infinite; color: #409eff; }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
.chat-input-area { padding: 10px 12px; border-top: 1px solid #ebeef5; flex-shrink: 0; }
.chat-suggestions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 12px 0;
  flex-shrink: 0;
}
.suggestion-chip {
  font-size: 12px;
  padding: 4px 12px;
  border-radius: 14px;
  background: #ecf5ff;
  color: #409eff;
  cursor: pointer;
  border: 1px solid #d9ecff;
  transition: all 0.15s;
  user-select: none;
}
.suggestion-chip:hover { background: #409eff; color: #fff; border-color: #409eff; }
</style>
