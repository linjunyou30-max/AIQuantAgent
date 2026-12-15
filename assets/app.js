const API_BASE = "http://127.0.0.1:8765";
let backendOnline = false;
let orderIds = [];

let agents = [
  ["数据智能体", "行情与基本面数据更新", 78, 120, "ok"],
  ["因子智能体", "因子计算与特征更新", 65, 98, "ok"],
  ["研究智能体", "宏观与行业研究分析", 60, 156, "ok"],
  ["策略智能体", "策略信号生成", 72, 210, "warn"],
  ["风控智能体", "风险评估与限额检查", 88, 135, "ok"],
  ["执行智能体", "订单生成与路由", 55, 142, "ok"],
  ["监控智能体", "持仓与异常监控", 68, 118, "ok"],
];

let tradePlans = [
  ["600519", "贵州茅台", "买入", "8.00%", "多因子增强_v3", 0.82, "通过", "待审批"],
  ["300750", "宁德时代", "买入", "7.50%", "成长动量_v2", 0.76, "通过", "待审批"],
  ["601318", "中国平安", "卖出", "0.00%", "风险对冲_v1", 0.71, "通过", "已加入队列"],
  ["000333", "美的集团", "买入", "5.00%", "行业轮动_v3", 0.69, "通过", "已加入队列"],
  ["002594", "比亚迪", "卖出", "0.00%", "风控减仓_v1", 0.64, "拒绝", "已拒绝"],
  ["600036", "招商银行", "买入", "6.00%", "红利策略_v2", 0.61, "通过", "已执行(模拟盘)"],
  ["601888", "中国中免", "买入", "3.50%", "复合因子_v1", 0.58, "通过", "已执行(模拟盘)"],
  ["688111", "金山办公", "买入", "2.50%", "事件驱动_v2", 0.55, "通过", "排队中"],
];

let orders = [
  ["15:30:27", "600519", "贵州茅台", "买入", 100, 0.82, "通过", "待审批"],
  ["15:30:28", "300750", "宁德时代", "买入", 200, 0.76, "通过", "待审批"],
  ["15:29:58", "601318", "中国平安", "卖出", 300, 0.71, "通过", "模拟盘执行中"],
  ["15:29:55", "000333", "美的集团", "买入", 150, 0.69, "通过", "模拟盘执行中"],
  ["15:28:31", "600036", "招商银行", "买入", 200, 0.61, "通过", "已执行(模拟盘)"],
];

let audits = [
  ["15:30:27", "策略 -> 研究", "通过", "策略信号生成，置信度 0.82，逻辑：业绩稳健+估值修复"],
  ["15:30:27", "研究 -> 风控", "通过", "风险评估通过，预期波动 1.32%，最大回撤可控"],
  ["15:30:28", "风控 -> 人工确认", "等待中", "需要人工确认，模拟盘自动执行，实盘需确认"],
  ["15:30:28", "人工确认 -> 执行", "等待中", "审批中..."],
  ["15:29:58", "执行 -> 监控", "等待中", "等待执行..."],
  ["15:29:58", "策略 -> 研究", "通过", "策略信号生成，置信度 0.71，逻辑：风险对冲需求"],
];

let risks = [
  ["单票仓位上限", "10.00 %", true],
  ["单笔金额上限", "500,000 元", true],
  ["今日最大亏损", "50,000 元", true],
  ["重复下单拦截", "30 秒", true],
  ["涨跌停过滤", "启用", true],
  ["数据延迟熔断", "延迟 > 3s", true],
  ["只允许平仓", "关闭", false],
];

let candidates = [
  ["1", "600519", "贵州茅台", "82.4", "强", "稳中向上", "中"],
  ["2", "300750", "宁德时代", "76.1", "强", "修复", "中"],
  ["3", "000333", "美的集团", "69.3", "中", "震荡偏强", "低"],
  ["4", "600036", "招商银行", "61.8", "中", "红利稳定", "低"],
  ["5", "688111", "金山办公", "55.4", "弱", "事件驱动", "中高"],
];

let positions = [];
let fills = [];
let symbols = [];
let backtest = null;
let dataHealth = null;
let adapterState = null;
let brokerReadOnly = null;
let windowScan = null;
let controlScan = null;
let ocrScan = null;
let ocrMapping = null;
let yhProbe = null;
let yhBridge = null;
let yhBridgeInstall = null;
let liveReadiness = null;
let liveWorkflow = null;
let runtimeState = null;
let executionPreview = null;
let executionPreflight = null;
let liveShadowSessions = [];
let liveExecutionGuard = null;
let topControlBusy = false;

let researchTasks = [
  ["新闻情绪扫描", "已完成", "发现消费与电力设备情绪回暖，AI 风险评分中性。"],
  ["龙虎榜追踪", "运行中", "游资活跃度升高，但短线拥挤度接近阈值。"],
  ["财务质量复核", "已完成", "候选股现金流质量良好，剔除 2 个高负债标的。"],
  ["板块轮动检测", "等待中", "等待收盘后更新行业强度排名。"],
];

let aiCopy = `今日市场情绪偏谨慎，量能缩减。系统在高胜率方向上选择 8 只标的作为交易计划。

1. 贵州茅台、宁德时代：基本面稳健，估值处于合理区间，资金流入明显，建议中长周期配置。
2. 中国平安：保险板块短期承压，建议降低仓位规避波动。
3. 美的集团：行业景气度回升，估值安全边际较高，适合波段持有。

风险提示：当前持仓集中在电力设备与银行板块，注意行业相关性风险。实盘交易仍保持锁定，所有真实订单必须人工确认。`;

let aiMeta = {
  provider: "local",
  model: "本地规则解释器",
  mode: "fallback",
  generated_at: "--:--:--",
  cached: false,
};

function $(id) {
  return document.getElementById(id);
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatMoney(value) {
  return Number(value || 0).toLocaleString("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatSigned(value) {
  const num = Number(value || 0);
  const sign = num > 0 ? "+" : "";
  return `${sign}${formatMoney(num)}`;
}

function formatOptionalMoney(value) {
  if (value === null || value === undefined || value === "") return "--";
  return formatMoney(value);
}

function applyPnlClass(element, value) {
  if (!element) return;
  element.classList.toggle("red", Number(value) > 0);
  element.classList.toggle("green", Number(value) < 0);
}

function renderAgents() {
  $("agentList").innerHTML = agents.map(agent => {
    const [name, task, progress, latency, state] = Array.isArray(agent)
      ? agent
      : [agent.name, agent.task, agent.progress, agent.latency, agent.state];
    return `
    <div class="agent-card">
      <div class="agent-top">
        <div class="agent-name"><span class="dot ${state === "warn" ? "warn" : ""}"></span>${name}</div>
        <div class="agent-status ${state === "warn" ? "amber" : ""}">${state === "warn" ? "运行中" : "运行中"}</div>
      </div>
      <div class="agent-meta"><span>心跳：${currentTime()}</span><span>延迟：${latency}ms</span></div>
      <div class="progress"><div class="bar"><i style="width:${progress}%"></i></div><span>${progress}%</span></div>
      <div class="agent-meta"><span>任务：${task}</span></div>
    </div>
  `}).join("");
}

function renderTradePlans() {
  $("tradePlanRows").innerHTML = tradePlans.map(row => {
    const [code, name, side, weight, source, confidence, risk, status] = row;
    const sideClass = side === "买入" ? "buy" : "sell";
    const riskClass = risk === "通过" ? "green" : "red";
    const statusClass = status.includes("待") ? "amber" : status.includes("拒") ? "red" : "green";
    return `<tr>
      <td>${code}</td><td>${name}</td><td class="${sideClass}">${side}</td><td>${weight}</td>
      <td>${source}</td><td class="green">${confidence.toFixed(2)}</td><td class="${riskClass}">${risk}</td><td class="${statusClass} status">${status}</td>
    </tr>`;
  }).join("");
}

function renderOrders() {
  $("orderRows").innerHTML = orders.map((row, index) => {
    const [time, code, name, side, qty, ai, risk, state] = row;
    const approve = state === "待审批"
      ? `<button class="action-btn" data-approve="${index}">批准(模拟盘)</button> <button class="action-btn locked">实盘确认</button>`
      : `<span class="cyan">${state}</span>`;
    return `<tr>
      <td>${time}</td><td>${code}</td><td>${name}</td><td class="${side === "买入" ? "buy" : "sell"}">${side}</td>
      <td>${qty}</td><td class="green">${ai.toFixed(2)}</td><td class="green">${risk}</td><td>${approve}</td>
    </tr>`;
  }).join("");
  document.querySelectorAll("[data-approve]").forEach(btn => {
    btn.addEventListener("click", () => approveOrder(Number(btn.dataset.approve)));
  });
}

function renderAudit() {
  $("auditRows").innerHTML = audits.map(([time, chain, status, detail]) => {
    const cls = status === "通过" ? "green" : "amber";
    return `<tr><td>${time}</td><td>${chain}</td><td class="${cls} status">${status}</td><td>${detail}</td></tr>`;
  }).join("");
}

function renderRisks() {
  const html = risks.map((risk, index) => {
    const [name, value, on] = Array.isArray(risk)
      ? risk
      : [risk.name, risk.value, risk.enabled];
    return `
    <div class="risk-item">
      <div class="risk-line"><span>${name}</span><button class="switch ${on ? "" : "off"}" data-risk="${index}" aria-label="${name}"></button></div>
      <div class="risk-value">${value}</div>
    </div>
  `}).join("");
  $("riskSwitches").innerHTML = html;
  $("riskConfigRows").innerHTML = html;
  document.querySelectorAll("[data-risk]").forEach(btn => {
    btn.addEventListener("click", () => {
      const idx = Number(btn.dataset.risk);
      if (Array.isArray(risks[idx])) {
        risks[idx][2] = !risks[idx][2];
      } else {
        risks[idx].enabled = !risks[idx].enabled;
      }
      const item = risks[idx];
      const name = Array.isArray(item) ? item[0] : item.name;
      const enabled = Array.isArray(item) ? item[2] : item.enabled;
      log(`风控智能体 更新风控开关：${name} -> ${enabled ? "启用" : "关闭"}`);
      renderRisks();
    });
  });
}

function renderCandidates() {
  $("candidateRows").innerHTML = candidates.map(row => `
    <tr><td>${row[0]}</td><td>${row[1]}</td><td>${row[2]}</td><td class="green">${row[3]}</td><td>${row[4]}</td><td>${row[5]}</td><td class="amber">${row[6]}</td></tr>
  `).join("");
}

function renderResearch() {
  $("researchList").innerHTML = researchTasks.map(([title, state, desc]) => `
    <div class="research-card"><strong>${title}</strong><div class="${state === "运行中" ? "amber" : "green"}">${state}</div><p>${desc}</p></div>
  `).join("");
}

function renderPositions() {
  const rows = positions.length
    ? positions.map(item => `
      <tr>
        <td>${item.code}</td>
        <td>${item.name}</td>
        <td>${item.quantity}</td>
        <td>${formatMoney(item.avg_price)}</td>
        <td>${formatMoney(item.last_price)}</td>
        <td>${formatMoney(item.market_value)}</td>
        <td class="${Number(item.unrealized_pnl || 0) >= 0 ? "red" : "green"}">${formatSigned(item.unrealized_pnl)}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="7" class="muted">暂无模拟持仓，批准买入订单后会自动生成。</td></tr>`;
  if ($("positionRows")) $("positionRows").innerHTML = rows;
}

function renderFills() {
  const rows = fills.length
    ? fills.map(item => `
      <tr>
        <td>${String(item.created_at || "").slice(11, 19) || "--"}</td>
        <td>${item.code}</td>
        <td class="${item.direction === "买入" ? "buy" : "sell"}">${item.direction}</td>
        <td>${item.quantity}</td>
        <td>${formatMoney(item.price)}</td>
        <td>${formatMoney(item.fee)}</td>
        <td>${formatMoney(item.slippage)}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="7" class="muted">暂无成交记录。</td></tr>`;
  if ($("fillRows")) $("fillRows").innerHTML = rows;
}

function renderBrokerReadOnly() {
  const snapshot = brokerReadOnly || {
    read_state: "pending",
    message: "同花顺只读账户待检测。",
    account: {},
    positions: [],
    orders: [],
    fills: [],
    checks: [],
  };
  const account = snapshot.account || {};
  const stateTextMap = {
    pending: "待检测",
    unavailable: "不可用",
    disabled: "未启用",
    client_not_detected: "未检测客户端",
    dependency_missing: "缺少依赖",
    window_mapping_pending: "等待控件映射",
    bridge_stale: "桥接断开",
    bridge_missing_fields: "字段缺失",
    ocr_missing_fields: "字段缺失",
    ready: "可读取",
    unsupported_adapter: "不支持",
  };
  const stateText = stateTextMap[snapshot.read_state] || snapshot.read_state || "未知";
  const stateClass = snapshot.read_state === "ready" ? "green" : "amber";

  if ($("brokerReadStatus")) {
    $("brokerReadStatus").textContent = stateText;
    $("brokerReadStatus").className = stateClass;
  }
  if ($("brokerAccountId")) $("brokerAccountId").textContent = account.account_id || "--";
  if ($("brokerCash")) $("brokerCash").textContent = formatOptionalMoney(account.available_cash ?? account.cash);
  if ($("brokerAsset")) $("brokerAsset").textContent = formatOptionalMoney(account.total_asset);
  if ($("brokerReadMessage")) $("brokerReadMessage").textContent = snapshot.message || "同花顺只读账户待检测。";
  if ($("brokerHealthText")) $("brokerHealthText").textContent = `${stateText}：${snapshot.message || "--"}`;

  const positionRows = (snapshot.positions || []).length
    ? snapshot.positions.map(item => `
      <tr>
        <td>${item.code || "--"}</td><td>${item.name || "--"}</td><td>${item.quantity ?? "--"}</td>
        <td>${item.available ?? "--"}</td><td>${formatOptionalMoney(item.cost_price)}</td>
        <td>${formatOptionalMoney(item.last_price)}</td><td>${formatOptionalMoney(item.pnl)}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="7" class="muted">暂无同花顺只读持仓数据。${snapshot.message || ""}</td></tr>`;
  if ($("brokerPositionRows")) $("brokerPositionRows").innerHTML = positionRows;

  const brokerEvents = [
    ...(snapshot.orders || []).map(item => ({ ...item, type: "委托" })),
    ...(snapshot.fills || []).map(item => ({ ...item, type: "成交" })),
  ];
  const orderRows = brokerEvents.length
    ? brokerEvents.map(item => `
      <tr>
        <td>${item.type}</td><td>${item.time || "--"}</td><td>${item.code || "--"}</td>
        <td>${item.direction || "--"}</td><td>${item.quantity ?? "--"}</td>
        <td>${formatOptionalMoney(item.price)}</td><td>${item.status || "--"}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="7" class="muted">暂无同花顺只读委托/成交数据。实盘下单仍未开放。</td></tr>`;
  if ($("brokerOrderRows")) $("brokerOrderRows").innerHTML = orderRows;

  const checkRows = (snapshot.checks || []).length
    ? snapshot.checks.map(item => `
      <div><span>${item.name || "--"}</span><strong class="${item.status === "通过" ? "green" : item.status === "锁定" ? "amber" : "muted"}">${item.status || "--"}</strong><p>${item.detail || ""}</p></div>
    `).join("")
    : "";
  if ($("brokerCheckRows")) $("brokerCheckRows").innerHTML = checkRows;
}

function renderLiveReadiness() {
  const readiness = liveReadiness || {
    state: "unknown",
    title: "等待检查",
    score: 0,
    can_auto_trade: false,
    next_action: "等待本地后端返回实盘就绪度。",
    checks: [],
  };
  const stateTextMap = {
    live_ready: "可实盘",
    blocked_readonly: "等只读",
    blocked_orders: "等委托",
    blocked_execution: "等下单通道",
    locked: "实盘锁定",
    blocked: "有阻断",
    unknown: "待检查",
  };
  const stateText = stateTextMap[readiness.state] || readiness.state || "待检查";
  if ($("liveReadinessScore")) $("liveReadinessScore").textContent = `${readiness.score || 0}%`;
  if ($("liveReadinessState")) {
    $("liveReadinessState").textContent = stateText;
    $("liveReadinessState").className = readiness.can_auto_trade ? "green" : "amber";
  }
  if ($("liveReadinessTitle")) $("liveReadinessTitle").textContent = readiness.title || "等待检查";
  if ($("liveReadinessAction")) $("liveReadinessAction").textContent = readiness.next_action || "--";
  if ($("liveAutoTrade")) {
    $("liveAutoTrade").textContent = readiness.can_auto_trade ? "允许" : "禁止";
    $("liveAutoTrade").className = readiness.can_auto_trade ? "green" : "red";
  }
  const checks = readiness.checks || [];
  const rows = checks.length
    ? checks.map(item => {
      const cls = item.status === "pass" ? "green" : item.status === "warn" ? "amber" : "red";
      const statusText = item.status === "pass" ? "通过" : item.status === "warn" ? "提醒" : "阻断";
      return `<div>
        <span>${item.name || "--"}${item.required ? " · 必需" : " · 可选"}</span>
        <strong class="${cls}">${statusText}</strong>
        <p>${item.detail || ""}</p>
      </div>`;
    }).join("")
    : `<div><span>实盘就绪检查</span><strong class="amber">待检查</strong><p>等待后端返回检查项。</p></div>`;
  if ($("liveReadinessRows")) $("liveReadinessRows").innerHTML = rows;
}

function renderExecutionPreview() {
  const select = $("executionPreviewOrder");
  const pendingOptions = orders.map((row, index) => ({ row, id: orderIds[index] }))
    .filter(item => item.id && item.row[7] === "待审批");
  if (select) {
    const previous = select.value;
    select.innerHTML = pendingOptions.length
      ? pendingOptions.map(item => `<option value="${item.id}">${escapeHtml(item.row[1])} ${escapeHtml(item.row[2])} · ${escapeHtml(item.row[3])} ${item.row[4]} 股</option>`).join("")
      : `<option value="">暂无待审批订单</option>`;
    if (pendingOptions.some(item => String(item.id) === previous)) select.value = previous;
  }

  const preview = executionPreview;
  const preflight = executionPreflight;
  if ($("executionPreviewStatus")) {
    $("executionPreviewStatus").textContent = preflight ? `${preflight.score || 0}%` : "未运行";
    $("executionPreviewStatus").className = preflight && !(preflight.blockers || []).length ? "green" : "amber";
  }
  if ($("executionPreviewMapping")) {
    const mapped = preview?.mapping?.mapped_required_count || 0;
    const required = preview?.mapping?.required_count || 8;
    $("executionPreviewMapping").textContent = `${mapped} / ${required}`;
    $("executionPreviewMapping").className = preview?.mapping?.complete ? "green" : "amber";
  }
  if ($("executionPreviewBlockerCount")) {
    $("executionPreviewBlockerCount").textContent = preflight ? String((preflight.blockers || []).length) : "--";
    $("executionPreviewBlockerCount").className = preflight && !(preflight.blockers || []).length ? "green" : "red";
  }
  if ($("executionPreviewMessage")) {
    $("executionPreviewMessage").textContent = preflight?.message || "选择待审批订单后运行实盘前检查。";
  }

  if ($("executionPreflightChecks")) {
    const categoryLabels = {
      data: "数据链路",
      account: "账户能力",
      order: "订单有效性",
      risk: "风险约束",
      mapping: "执行与撤单映射",
      safety: "安全边界",
      system: "系统状态",
    };
    const groups = {};
    (preflight?.checks || []).forEach(item => {
      const category = item.category || "system";
      if (!groups[category]) groups[category] = [];
      groups[category].push(item);
    });
    $("executionPreflightChecks").innerHTML = Object.keys(groups).length
      ? Object.entries(groups).map(([category, items]) => `
        <div class="preflight-group">
          <div class="split-title">${categoryLabels[category] || "系统状态"}</div>
          <div class="adapter-status-grid readonly-checks">
            ${items.map(item => {
              const cls = item.status === "pass" ? "green" : item.status === "warn" ? "amber" : "red";
              const status = item.status === "pass" ? "通过" : item.status === "warn" ? "提醒" : "阻断";
              return `<div><span>${escapeHtml(item.name || item.key)}</span><strong class="${cls}">${status}</strong><p>${escapeHtml(item.detail || "")}</p></div>`;
            }).join("")}
          </div>
        </div>
      `).join("")
      : `<div class="adapter-status-grid readonly-checks"><div><span>订单级检查</span><strong class="amber">待运行</strong><p>选择一笔待审批订单开始检查。</p></div></div>`;
  }

  if ($("executionPreviewSteps")) {
    $("executionPreviewSteps").innerHTML = (preview?.steps || []).length
      ? preview.steps.map(item => `
        <div>
          <span>${item.sequence}. ${escapeHtml(item.label)}</span>
          <strong class="${item.status === "mapped" ? "green" : "amber"}">${item.status === "mapped" ? "已映射" : "缺坐标"}</strong>
          <p>${escapeHtml(item.value)}${item.coordinate ? ` · ${item.coordinate.x}, ${item.coordinate.y}` : ""}</p>
        </div>
      `).join("")
      : `<div><span>预演步骤</span><strong class="amber">待生成</strong><p>不会执行真实动作。</p></div>`;
  }
  if ($("executionPreviewBlockers")) {
    $("executionPreviewBlockers").innerHTML = (preflight?.next_actions || []).length
      ? preflight.next_actions.map(item => `
        <div><span>${escapeHtml(item.name || item.key)}</span><strong class="red">待完成</strong><p>${escapeHtml(item.detail || "")}</p></div>
      `).join("")
      : `<div><span>下一步动作</span><strong class="amber">待检查</strong><p>检查不会解除实盘锁。</p></div>`;
  }
}

function renderLiveShadowSessions() {
  const stateLabels = {
    blocked_preflight: "前置阻断",
    ready_shadow: "影子就绪",
    waiting_feedback: "等待回报",
    acknowledged: "已报",
    partially_filled: "部分成交",
    filled: "全部成交",
    cancelled: "已撤单",
    rejected: "已拒绝",
    timeout_ack: "回报超时",
    timeout_fill: "成交超时",
    timeout_partial: "部成停滞",
  };
  const latest = liveShadowSessions[0] || null;
  const timeoutCount = liveShadowSessions.filter(item => String(item.state || "").startsWith("timeout_")).length;
  if ($("shadowSessionCount")) $("shadowSessionCount").textContent = String(liveShadowSessions.length);
  if ($("shadowLatestState")) {
    $("shadowLatestState").textContent = latest ? (stateLabels[latest.state] || latest.state) : "未建立";
    $("shadowLatestState").className = latest && ["filled", "cancelled"].includes(latest.state) ? "green" : "amber";
  }
  if ($("shadowTimeoutCount")) {
    $("shadowTimeoutCount").textContent = String(timeoutCount);
    $("shadowTimeoutCount").className = timeoutCount ? "red" : "green";
  }
  if ($("liveShadowRows")) {
    $("liveShadowRows").innerHTML = liveShadowSessions.length
      ? liveShadowSessions.map(item => {
        const order = item.order || {};
        const terminal = ["filled", "cancelled"].includes(item.state);
        const rejected = item.state === "rejected" || item.state === "blocked_preflight" || String(item.state || "").startsWith("timeout_");
        const cls = terminal ? "green" : rejected ? "red" : "amber";
        return `<div>
          <span>#${item.id} · ${escapeHtml(order.code || "--")} ${escapeHtml(order.direction || "--")}</span>
          <strong class="${cls}">${escapeHtml(stateLabels[item.state] || item.state || "--")}</strong>
          <p>成交 ${item.filled_quantity || 0}/${order.quantity || 0} · 匹配 ${escapeHtml(item.match_confidence || "none")} · 检查 ${item.preflight_score || 0}% · 最近对账 ${escapeHtml(item.last_checked_at || "--")}</p>
        </div>`;
      }).join("")
      : `<div><span>影子执行会话</span><strong class="amber">未建立</strong><p>选择待审批订单后建立影子会话。</p></div>`;
  }
}

function renderLiveExecutionGuard() {
  const guard = liveExecutionGuard || {};
  const rate = guard.rate || {};
  if ($("liveGuardDriver")) {
    $("liveGuardDriver").textContent = guard.driver_ready ? "已就绪" : "未配置";
    $("liveGuardDriver").className = guard.driver_ready ? "green" : "red";
  }
  if ($("liveGuardActive")) $("liveGuardActive").textContent = String(guard.active_authorizations || 0);
  if ($("liveGuardToday")) $("liveGuardToday").textContent = String(rate.today_dispatch_count || 0);
  if ($("liveGuardErrors")) {
    $("liveGuardErrors").textContent = String(rate.consecutive_errors || 0);
    $("liveGuardErrors").className = rate.fused ? "red" : "green";
  }
  if ($("liveGuardMessage")) $("liveGuardMessage").textContent = guard.message || "等待执行授权状态。";
  if ($("liveGuardRows")) {
    const rows = [
      ["授权挑战", `${guard.challenge_ttl_seconds || 300} 秒`, "绑定订单与影子会话，过期后自动失效"],
      ["一次性令牌", `${guard.token_ttl_seconds || 60} 秒`, "数据库只保存哈希，使用一次后立即作废"],
      ["申报频率", `${rate.last_second_count || 0} / 秒`, "重复订单、每秒和每日上限在执行前复核"],
      ["熔断状态", rate.fused ? "已熔断" : "正常", "连续错误阻断新增委托；暂停或重启撤销全部未用授权"],
    ];
    $("liveGuardRows").innerHTML = rows.map(([name, value, detail], index) => `
      <div><span>${escapeHtml(name)}</span><strong class="${index === 3 && rate.fused ? "red" : "amber"}">${escapeHtml(value)}</strong><p>${escapeHtml(detail)}</p></div>
    `).join("");
  }
}

function renderLiveWorkflow() {
  const workflow = liveWorkflow || {
    title: "等待检查",
    state: "pending",
    score: 0,
    next_action: "等待本地后端返回现场闭环状态。",
    stages: [],
    blockers: [],
  };
  if ($("liveWorkflowTitle")) $("liveWorkflowTitle").textContent = workflow.title || "等待检查";
  if ($("liveWorkflowScore")) {
    $("liveWorkflowScore").textContent = `${workflow.score || 0}%`;
    $("liveWorkflowScore").className = Number(workflow.score || 0) >= 80 ? "green" : "amber";
  }
  if ($("liveWorkflowState")) {
    const blocked = (workflow.blockers || []).length > 0;
    $("liveWorkflowState").textContent = blocked ? "待完成" : "已闭环";
    $("liveWorkflowState").className = blocked ? "amber" : "green";
  }
  if ($("liveWorkflowBlockers")) {
    const count = (workflow.blockers || []).length;
    $("liveWorkflowBlockers").textContent = String(count);
    $("liveWorkflowBlockers").className = count ? "red" : "green";
  }
  if ($("liveWorkflowAction")) {
    $("liveWorkflowAction").textContent = workflow.next_action || "继续完成现场实采闭环。";
  }
  if ($("liveWorkflowRows")) {
    const stages = workflow.stages || [];
    $("liveWorkflowRows").innerHTML = stages.length
      ? stages.map(item => {
        const cls = item.status === "pass" ? "green" : item.status === "warn" ? "amber" : "red";
        const label = item.status === "pass" ? "通过" : item.status === "warn" ? "提醒" : "阻断";
        return `<div>
          <span>${escapeHtml(item.name || item.key)}</span>
          <strong class="${cls}">${label}</strong>
          <p>${escapeHtml(item.detail || item.action || "")}</p>
        </div>`;
      }).join("")
      : `<div><span>现场闭环</span><strong class="amber">待检查</strong><p>等待本地后端返回状态。</p></div>`;
  }
}

function renderWindowScan() {
  const scan = windowScan || {
    scan_state: "pending",
    message: "同花顺窗口扫描待执行。",
    matched_windows: [],
    visible_window_count: 0,
    pywinauto_available: false,
    mapping_ready: false,
    mapping_targets: [],
  };
  const stateTextMap = {
    pending: "待扫描",
    client_not_detected: "未检测客户端",
    process_found_no_window: "有进程无窗口",
    window_found: "发现窗口",
    unsupported_adapter: "不支持",
  };
  const stateText = stateTextMap[scan.scan_state] || scan.scan_state || "未知";
  if ($("windowScanStatus")) {
    $("windowScanStatus").textContent = stateText;
    $("windowScanStatus").className = scan.scan_state === "window_found" ? "green" : "amber";
  }
  if ($("windowVisibleCount")) $("windowVisibleCount").textContent = String(scan.visible_window_count ?? "--");
  if ($("windowAutomation")) {
    $("windowAutomation").textContent = scan.pywinauto_available ? "pywinauto 可用" : "pywinauto 未安装";
    $("windowAutomation").className = scan.pywinauto_available ? "green" : "amber";
  }
  if ($("windowMappingReady")) {
    $("windowMappingReady").textContent = scan.mapping_ready ? "已完成" : "未完成";
    $("windowMappingReady").className = scan.mapping_ready ? "green" : "amber";
  }
  if ($("windowScanTime")) $("windowScanTime").textContent = scan.updated_at || "--";
  if ($("windowScanMessage")) {
    const timePrefix = scan.updated_at ? `最后扫描：${scan.updated_at}。` : "";
    $("windowScanMessage").textContent = `${timePrefix}${scan.message || "同花顺窗口扫描待执行。"}`;
  }

  const windows = scan.matched_windows || [];
  const rows = windows.length
    ? windows.map(item => `
      <tr><td>${item.pid ?? "--"}</td><td>${item.process || "--"}</td><td>${item.title || "--"}</td></tr>
    `).join("")
    : `<tr><td colspan="3" class="muted">${scan.message || "暂无匹配窗口。"}</td></tr>`;
  if ($("windowScanRows")) $("windowScanRows").innerHTML = rows;

  const targets = scan.mapping_targets || [];
  const targetRows = targets.length
    ? targets.map(item => `
      <div>
        <span>${item.name || "--"}${item.required ? " · 必需" : " · 可选"}</span>
        <strong class="${item.ready ? "green" : "amber"}">${item.status || "等待映射"}</strong>
        <p>${item.detail || ""}</p>
      </div>
    `).join("")
    : `<div><span>映射清单</span><strong class="amber">待生成</strong><p>请先执行窗口扫描。</p></div>`;
  if ($("mappingTargetRows")) $("mappingTargetRows").innerHTML = targetRows;
}

function renderControlScan() {
  const scan = controlScan || {
    scan_state: "not_run",
    message: "尚未执行控件扫描。请先确认同花顺交易窗口已打开，再点击扫描控件。",
    candidates: [],
    mapping_targets: [],
  };
  const stateTextMap = {
    not_run: "未扫描",
    unavailable: "不可用",
    client_not_detected: "未检测客户端",
    dependency_missing: "缺少依赖",
    window_not_found: "未连接窗口",
    scanned: "已扫描",
    scanned_no_candidate: "无候选",
    scan_failed: "扫描失败",
    unsupported_adapter: "不支持",
  };
  const stateText = stateTextMap[scan.scan_state] || scan.scan_state || "未知";
  const good = scan.scan_state === "scanned";
  if ($("controlScanStatus")) {
    $("controlScanStatus").textContent = stateText;
    $("controlScanStatus").className = good ? "green" : "amber";
  }
  if ($("controlScanTime")) $("controlScanTime").textContent = scan.updated_at || "--";
  if ($("controlCount")) $("controlCount").textContent = String(scan.control_count ?? 0);
  if ($("controlCandidateCount")) $("controlCandidateCount").textContent = String(scan.candidate_count ?? (scan.candidates || []).length);
  if ($("controlMappingReady")) {
    $("controlMappingReady").textContent = scan.mapping_ready ? "已具备候选" : "未完成";
    $("controlMappingReady").className = scan.mapping_ready ? "green" : "amber";
  }
  if ($("controlScanMessage")) {
    const elapsed = scan.elapsed_ms ? `耗时 ${scan.elapsed_ms}ms。` : "";
    $("controlScanMessage").textContent = `${elapsed}${scan.message || "同花顺控件扫描待执行。"}`;
  }

  const candidates = scan.candidates || [];
  const candidateRows = candidates.length
    ? candidates.slice(0, 16).map(item => `
      <tr>
        <td>${item.target_name || "--"}</td>
        <td>${item.name || item.automation_id || "--"}</td>
        <td>${item.control_type || "--"}</td>
        <td>${Number(item.score || 0).toFixed(2)}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="4" class="muted">${scan.message || "暂无控件候选。"}</td></tr>`;
  if ($("controlCandidateRows")) $("controlCandidateRows").innerHTML = candidateRows;

  const targets = scan.mapping_targets || [];
  const targetRows = targets.length
    ? targets.map(item => `
      <div>
        <span>${item.name || "--"}${item.required ? " · 必需" : " · 可选"}</span>
        <strong class="${item.ready ? "green" : "amber"}">${item.status || "等待映射"}</strong>
        <p>${item.best_candidate ? `候选：${item.best_candidate.name || item.best_candidate.automation_id || "--"}，置信 ${Number(item.score || 0).toFixed(2)}` : item.detail || ""}</p>
      </div>
    `).join("")
    : `<div><span>控件候选</span><strong class="amber">待扫描</strong><p>点击扫描控件后生成。</p></div>`;
  if ($("controlTargetRows")) $("controlTargetRows").innerHTML = targetRows;
}

function renderOcrScan() {
  const scan = ocrScan || {
    scan_state: "not_run",
    read_state: "not_run",
    message: "尚未执行截图识别。请打开同花顺交易窗口的“查询 -> 资金股份 / 当日委托 / 当日成交”页面后点击采集。",
    ocr_available: false,
    regions: [],
    account: {},
    positions: [],
    checks: [],
  };
  const stateTextMap = {
    not_run: "未采集",
    captured: "已截图",
    ready: "已识别",
    wrong_page: "页面不对",
    page_mismatch: "目标页不匹配",
    ocr_no_data: "未识别数据",
    ocr_unavailable: "缺少 OCR",
    ocr_missing_fields: "字段缺失",
    capture_failed: "截图失败",
    unsupported_adapter: "不支持",
  };
  const stateText = stateTextMap[scan.scan_state] || stateTextMap[scan.read_state] || scan.scan_state || "未知";
  const good = scan.scan_state === "ready";
  if ($("ocrScanStatus")) {
    $("ocrScanStatus").textContent = stateText;
    $("ocrScanStatus").className = good ? "green" : "amber";
  }
  if ($("ocrEngineStatus")) {
    $("ocrEngineStatus").textContent = scan.ocr_available ? (scan.ocr_engine || "可用") : "未安装";
    $("ocrEngineStatus").className = scan.ocr_available ? "green" : "amber";
  }
  const captureIntent = scan.capture_intent || {};
  if ($("ocrExpectedPage")) {
    $("ocrExpectedPage").textContent = captureIntent.expected_label || "自动识别";
    $("ocrExpectedPage").className = captureIntent.expected_page ? "cyan" : "muted";
  }
  if ($("ocrActualPage")) {
    $("ocrActualPage").textContent = captureIntent.actual_label || "--";
    $("ocrActualPage").className = captureIntent.matched === false ? "amber" : captureIntent.actual_page ? "green" : "muted";
  }
  if ($("ocrAccountFields")) $("ocrAccountFields").textContent = String(Object.keys(scan.account || {}).filter(key => !["account_id", "currency"].includes(key)).length);
  if ($("ocrPositionCount")) $("ocrPositionCount").textContent = String((scan.positions || []).length);
  if ($("ocrScanTime")) $("ocrScanTime").textContent = scan.updated_at || "--";
  if ($("ocrScanMessage")) {
    const detail = scan.ocr_detail ? ` OCR：${scan.ocr_detail}。` : "";
    $("ocrScanMessage").textContent = `${scan.message || "等待截图识别。"}${detail}`;
  }

  const img = $("ocrPreviewImage");
  if (img) {
    const url = scan.screenshot?.latest_url || scan.screenshot?.url;
    if (url) {
      img.src = `${url}?t=${encodeURIComponent(scan.updated_at || Date.now())}`;
      img.alt = "同花顺交易窗口截图";
      img.style.display = "";
    } else {
      img.removeAttribute("src");
      img.alt = "暂无截图";
      img.style.display = "none";
    }
  }

  const account = scan.account || {};
  const accountRows = Object.keys(account).length
    ? Object.entries(account).filter(([key]) => key !== "raw").map(([key, value]) => `
      <tr><td>${escapeHtml(key)}</td><td>${value === null || value === undefined ? "--" : escapeHtml(value)}</td></tr>
    `).join("")
    : `<tr><td colspan="2" class="muted">暂无 OCR 资金字段。</td></tr>`;
  if ($("ocrAccountRows")) $("ocrAccountRows").innerHTML = accountRows;

  const positions = scan.positions || [];
  const positionRows = positions.length
    ? positions.map(item => `
      <tr>
        <td>${item.code || "--"}</td><td>${item.name || "--"}</td><td>${item.quantity ?? "--"}</td>
        <td>${item.available ?? "--"}</td><td>${formatOptionalMoney(item.cost_price)}</td>
        <td>${formatOptionalMoney(item.last_price)}</td><td>${formatOptionalMoney(item.pnl)}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="7" class="muted">暂无 OCR 持仓识别结果。</td></tr>`;
  if ($("ocrPositionRows")) $("ocrPositionRows").innerHTML = positionRows;

  const regions = scan.regions || [];
  const regionRows = regions.length
    ? regions.map(item => `
      <div>
        <span>${item.name || item.key || "--"}</span>
        <strong class="${item.text_length ? "green" : "amber"}">${item.text_length ? `${item.text_length} 字` : "待 OCR"}</strong>
        <p>${[item.ocr_mode, item.latest_enhanced_url || item.latest_url].filter(Boolean).join(" · ") || "暂无切图"}</p>
      </div>
    `).join("")
    : `<div><span>区域切图</span><strong class="amber">待采集</strong><p>点击采集资金股份后生成。</p></div>`;
  if ($("ocrRegionRows")) $("ocrRegionRows").innerHTML = regionRows;

  const checks = scan.checks || [];
  const checkRows = checks.length
    ? checks.map(item => `
      <div><span>${item.name || "--"}</span><strong class="${item.status === "通过" ? "green" : item.status === "锁定" ? "amber" : "muted"}">${item.status || "--"}</strong><p>${item.detail || ""}</p></div>
    `).join("")
    : `<div><span>采集检查</span><strong class="amber">待采集</strong><p>不会点击、输入或下单。</p></div>`;
  if ($("ocrCheckRows")) $("ocrCheckRows").innerHTML = checkRows;

  const snapshots = scan.snapshots || {};
  const snapshotDefs = [
    ["funds", "资金股份", "切到“查询 -> 资金股份”后采集"],
    ["orders", "当日委托", "切到“查询 -> 当日委托”后采集"],
    ["fills", "当日成交", "切到“查询 -> 当日成交”后采集"],
  ];
  const snapshotRows = snapshotDefs.map(([key, label, hint]) => {
    const snap = snapshots[key] || null;
    const countText = key === "funds"
      ? `${Object.keys(snap?.account || {}).filter(name => !["account_id", "currency"].includes(name)).length} 个资金字段`
      : key === "orders"
        ? `${(snap?.orders || []).length} 条委托`
        : `${(snap?.fills || []).length} 条成交`;
    return `<div>
      <span>${label}</span>
      <strong class="${snap ? "green" : "amber"}">${snap ? "已采集" : "待采集"}</strong>
      <p>${snap ? `${snap.updated_at || "--"} · ${countText}` : hint}</p>
    </div>`;
  }).join("");
  if ($("ocrSnapshotRows")) $("ocrSnapshotRows").innerHTML = snapshotRows;

  const history = scan.capture_history || [];
  const historyRows = history.length
    ? history.slice(0, 8).map(item => {
      const expected = item.expected_label || "自动识别当前页";
      const actual = item.actual_label || "未知页面";
      const passed = item.status === "ready" && item.matched !== false;
      const status = passed ? "成功" : item.status === "page_mismatch" ? "错页" : item.status === "capture_failed" ? "失败" : "未通过";
      return `<div>
        <span>${escapeHtml(item.updated_at || item.requested_at || "--")} · ${escapeHtml(expected)}</span>
        <strong class="${passed ? "green" : "amber"}">${status}</strong>
        <p>实际：${escapeHtml(actual)} · ${item.snapshot_updated ? "快照已更新" : "快照未改动"}</p>
      </div>`;
    }).join("")
    : `<div><span>采集尝试</span><strong class="amber">暂无</strong><p>定向采集后会记录目标页、实际页和快照结果。</p></div>`;
  if ($("ocrCaptureHistoryRows")) $("ocrCaptureHistoryRows").innerHTML = historyRows;
}

function renderOcrMapping() {
  const mapping = ocrMapping || {
    mapping_state: "not_started",
    message: "等待读取已有交易窗口截图。",
    targets: [],
    points: {},
    image: {},
    required_count: 8,
    mapped_required_count: 0,
    stale_count: 0,
    environment: {},
  };
  const stateLabels = {
    no_screenshot: "无截图",
    not_started: "未开始",
    partial: "校准中",
    environment_changed: "环境已变化",
    complete: "已完成",
  };
  const complete = mapping.mapping_state === "complete";
  const stale = mapping.mapping_state === "environment_changed";
  if ($("ocrMappingStatus")) {
    $("ocrMappingStatus").textContent = stateLabels[mapping.mapping_state] || mapping.mapping_state || "未知";
    $("ocrMappingStatus").className = complete ? "green" : "amber";
  }
  if ($("ocrMappingCount")) {
    $("ocrMappingCount").textContent = `${mapping.mapped_required_count || 0} / ${mapping.required_count || 0}`;
    $("ocrMappingCount").className = complete ? "green" : "amber";
  }
  if ($("ocrMappingEnvironment")) {
    const environment = mapping.environment || {};
    $("ocrMappingEnvironment").textContent = complete
      ? `已绑定 ${environment.fingerprint_short || "当前窗口"}`
      : stale
        ? `需重标 ${mapping.stale_count || 0} 点`
        : environment.ready
          ? `待绑定 ${environment.fingerprint_short || "当前窗口"}`
          : "不可用";
    $("ocrMappingEnvironment").className = complete ? "green" : stale ? "red" : "amber";
  }
  if ($("ocrMappingTime")) $("ocrMappingTime").textContent = mapping.updated_at || "--";
  if ($("ocrMappingMessage")) $("ocrMappingMessage").textContent = mapping.message || "等待坐标校准。";

  const targets = mapping.targets || [];
  const select = $("ocrCalibrationTarget");
  if (select) {
    const previous = select.value;
    select.innerHTML = targets.map(item => `<option value="${escapeHtml(item.key)}">${escapeHtml(item.label)}${item.mapped ? " · 已绑定" : item.stale ? " · 需重标" : ""}</option>`).join("");
    if (targets.some(item => item.key === previous)) {
      select.value = previous;
    } else {
      const next = targets.find(item => !item.mapped) || targets[0];
      if (next) select.value = next.key;
    }
  }

  const image = $("ocrCalibrationImage");
  const imageUrl = mapping.image?.url;
  if (image) {
    if (imageUrl) {
      image.src = `${imageUrl}?t=${encodeURIComponent(mapping.image?.source_updated_at || mapping.updated_at || Date.now())}`;
      image.alt = "同花顺交易窗口坐标校准截图";
      image.style.display = "block";
    } else {
      image.removeAttribute("src");
      image.alt = "暂无可校准截图";
      image.style.display = "none";
    }
  }

  const points = mapping.points || {};
  if ($("ocrCalibrationMarkers")) {
    $("ocrCalibrationMarkers").innerHTML = Object.values(points).map((point, index) => `
      <button class="ocr-coordinate-marker" type="button" data-target="${escapeHtml(point.key)}"
        style="left:${Number(point.x_ratio || 0) * 100}%;top:${Number(point.y_ratio || 0) * 100}%"
        title="${escapeHtml(point.label || point.key)}">${index + 1}</button>
    `).join("");
  }

  if ($("ocrMappingTargetRows")) {
    $("ocrMappingTargetRows").innerHTML = targets.map((item, index) => `
      <div>
        <span>${index + 1}. ${escapeHtml(item.label)}</span>
        <strong class="${item.mapped ? "green" : item.stale ? "red" : "amber"}">${item.mapped ? "已绑定" : item.stale ? "已过期" : "待标记"}</strong>
        <p>${item.point
          ? `${item.point.x}, ${item.point.y} · ${Number(item.point.x_ratio).toFixed(4)}, ${Number(item.point.y_ratio).toFixed(4)} · ${escapeHtml(item.point.environment_fingerprint_short || "--")}`
          : item.stale_point
            ? escapeHtml(item.stale_point.stale_reason || "窗口环境变化，请重新标记")
            : "--"}</p>
      </div>
    `).join("");
  }
}

function renderYhProbe() {
  const probe = yhProbe || {
    probe_state: "not_run",
    message: "尚未收到远航版内置 Python 探针结果。",
    python: {},
    modules: {},
    capabilities: {},
    candidates: [],
  };
  const stateTextMap = {
    not_run: "未验证",
    received: "已收到",
  };
  const stateText = stateTextMap[probe.probe_state] || probe.probe_state || "未知";
  const received = probe.probe_state === "received";
  if ($("yhProbeStatus")) {
    $("yhProbeStatus").textContent = stateText;
    $("yhProbeStatus").className = received ? "green" : "amber";
  }
  if ($("yhProbeTime")) $("yhProbeTime").textContent = probe.updated_at || "--";
  if ($("yhProbePython")) $("yhProbePython").textContent = (probe.python?.version || "--").split(" ")[0];
  if ($("yhProbeCandidateCount")) $("yhProbeCandidateCount").textContent = String((probe.candidates || []).length);
  if ($("yhProbeMessage")) $("yhProbeMessage").textContent = probe.message || "尚未收到远航版内置 Python 探针结果。";

  const modules = probe.modules || {};
  const moduleRows = Object.entries(modules).length
    ? Object.entries(modules).map(([name, ok]) => `
      <div><span>${name}</span><strong class="${ok ? "green" : "muted"}">${ok ? "可用" : "缺失"}</strong></div>
    `).join("")
    : `<div><span>模块探测</span><strong class="amber">待回传</strong><p>在远航版 Python 编辑器运行探针后显示。</p></div>`;
  if ($("yhModuleRows")) $("yhModuleRows").innerHTML = moduleRows;

  const capabilities = probe.capabilities || {};
  const names = {
    account: "账户/资金",
    position: "持仓",
    orders: "委托",
    trades: "成交",
    quote: "行情/Level2",
    submit_order: "下单候选",
    cancel: "撤单候选",
  };
  const capabilityRows = Object.keys(names).map(key => {
    const items = capabilities[key] || [];
    return `
      <div>
        <span>${names[key]}</span>
        <strong class="${items.length ? "green" : "amber"}">${items.length ? `${items.length} 个候选` : "未发现"}</strong>
        <p>${items.slice(0, 4).join("、") || "暂无候选名称"}</p>
      </div>
    `;
  }).join("");
  if ($("yhCapabilityRows")) $("yhCapabilityRows").innerHTML = capabilityRows;
}

function renderYhBridgeInstall() {
  const install = yhBridgeInstall || {
    installed: false,
    source_exists: false,
    source_path: "AIQuantAgent/tools/yh_readonly_bridge.py",
    target_path: "C:\\同花顺远航版\\transaction\\script\\我的策略\\AIQuantAgent只读桥接.py",
    modified_at: null,
    size_bytes: 0,
    message: "正在等待安装状态。",
    run_steps: [],
    next_action: "刷新安装状态。",
  };
  if ($("yhBridgeInstallStatus")) {
    $("yhBridgeInstallStatus").textContent = install.installed ? "已安装" : "未安装";
    $("yhBridgeInstallStatus").className = install.installed ? "green" : "amber";
  }
  if ($("yhBridgeSourceStatus")) {
    $("yhBridgeSourceStatus").textContent = install.source_exists ? "存在" : "缺失";
    $("yhBridgeSourceStatus").className = install.source_exists ? "green" : "amber";
  }
  if ($("yhBridgeInstallTime")) $("yhBridgeInstallTime").textContent = install.modified_at || "--";
  if ($("yhBridgeInstallSize")) $("yhBridgeInstallSize").textContent = install.size_bytes ? `${install.size_bytes} B` : "--";
  if ($("yhBridgeInstallMessage")) $("yhBridgeInstallMessage").textContent = install.message || "等待安装状态。";
  if ($("yhBridgeSourcePath")) $("yhBridgeSourcePath").textContent = install.source_path || "--";
  if ($("yhBridgeTargetPath")) $("yhBridgeTargetPath").textContent = install.target_path || "--";
  if ($("yhBridgeNextAction")) $("yhBridgeNextAction").textContent = install.next_action || "运行远航版内的只读桥接脚本。";
  const steps = install.run_steps || [];
  if ($("yhBridgeRunSteps")) {
    $("yhBridgeRunSteps").innerHTML = steps.length
      ? steps.map((step, index) => `<li><span>${index + 1}</span>${escapeHtml(step)}</li>`).join("")
      : `<li><span>1</span>刷新安装状态后显示运行步骤。</li>`;
  }
}

function renderYhBridge() {
  const bridge = yhBridge || {
    bridge_state: "not_run",
    message: "尚未收到远航版只读桥接回传。",
    account: {},
    positions: [],
    orders: [],
    full_orders: [],
    api_flags: {},
    errors: [],
  };
  const stateTextMap = {
    not_run: "未运行",
    received: "在线",
    stale: "已断开",
  };
  const stateText = stateTextMap[bridge.bridge_state] || bridge.bridge_state || "未知";
  const online = bridge.bridge_state === "received";
  if ($("yhBridgeStatus")) {
    $("yhBridgeStatus").textContent = stateText;
    $("yhBridgeStatus").className = online ? "green" : "amber";
  }
  if ($("yhBridgeTime")) $("yhBridgeTime").textContent = bridge.updated_at || "--";
  if ($("yhBridgeAccountFields")) $("yhBridgeAccountFields").textContent = String(Object.keys(bridge.account || {}).length);
  if ($("yhBridgePositionCount")) $("yhBridgePositionCount").textContent = String((bridge.positions || []).length);
  if ($("yhBridgeOrderCount")) $("yhBridgeOrderCount").textContent = String((bridge.orders || []).length);
  if ($("yhBridgeMessage")) $("yhBridgeMessage").textContent = bridge.message || "尚未收到远航版只读桥接回传。";

  const account = bridge.account || {};
  const accountRows = Object.keys(account).length
    ? Object.entries(account).slice(0, 12).map(([key, value]) => `
      <tr><td>${key}</td><td>${value === null || value === undefined ? "--" : value}</td></tr>
    `).join("")
    : `<tr><td colspan="2" class="muted">暂无真实资金回传。</td></tr>`;
  if ($("yhBridgeAccountRows")) $("yhBridgeAccountRows").innerHTML = accountRows;

  const positions = bridge.positions || [];
  const positionRows = positions.length
    ? positions.slice(0, 12).map(item => `
      <tr>
        <td>${item.zqdm || item.code || "--"}</td>
        <td>${item.zqmc || item.name || "--"}</td>
        <td>${item.gpye ?? item.sjsl ?? item.quantity ?? "--"}</td>
        <td>${item.kyye ?? item.available ?? "--"}</td>
        <td>${item.cbj ?? item.cost_price ?? "--"}</td>
        <td>${item.yk ?? item.pnl ?? "--"}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="6" class="muted">暂无真实持仓回传。</td></tr>`;
  if ($("yhBridgePositionRows")) $("yhBridgePositionRows").innerHTML = positionRows;

  const flags = bridge.api_flags || {};
  const flagRows = Object.entries(flags).length
    ? Object.entries(flags).map(([key, value]) => `
      <div><span>${key}</span><strong class="${value ? "green" : "amber"}">${value ? "可见" : "未发现"}</strong></div>
    `).join("")
    : `<div><span>接口标记</span><strong class="amber">待回传</strong><p>远航只读桥接运行后显示。</p></div>`;
  if ($("yhBridgeFlagRows")) $("yhBridgeFlagRows").innerHTML = flagRows;
}

function renderSymbols() {
  const rows = symbols.length
    ? symbols.map(item => `
      <tr>
        <td>${item.code}</td>
        <td>${item.name}</td>
        <td><button class="action-btn locked" data-remove-symbol="${item.code}">移出</button></td>
      </tr>
    `).join("")
    : `<tr><td colspan="3" class="muted">暂无自选股。</td></tr>`;
  if ($("symbolRows")) $("symbolRows").innerHTML = rows;
  document.querySelectorAll("[data-remove-symbol]").forEach(btn => {
    btn.addEventListener("click", () => removeSymbol(btn.dataset.removeSymbol));
  });
}

function renderBacktest() {
  if (!backtest || !backtest.metrics) {
    if ($("backtestRows")) $("backtestRows").innerHTML = `<tr><td colspan="4" class="muted">暂无回测结果。</td></tr>`;
    return;
  }
  const metrics = backtest.metrics || {};
  if ($("btTotalReturn")) $("btTotalReturn").textContent = `${Number(metrics.total_return || 0).toFixed(2)}%`;
  if ($("btAnnualReturn")) $("btAnnualReturn").textContent = `${Number(metrics.annual_return || 0).toFixed(2)}%`;
  if ($("btMaxDrawdown")) $("btMaxDrawdown").textContent = `${Number(metrics.max_drawdown || 0).toFixed(2)}%`;
  if ($("btWinRate")) $("btWinRate").textContent = `${Number(metrics.win_rate || 0).toFixed(2)}%`;
  if ($("btSharpe")) $("btSharpe").textContent = Number(metrics.sharpe || 0).toFixed(2);
  if ($("btFutureCheck")) $("btFutureCheck").textContent = metrics.future_check || "--";
  if ($("backtestTime")) $("backtestTime").textContent = String(backtest.generated_at || "--").replace("T", " ");
  if ($("backtestSources")) $("backtestSources").textContent = (backtest.data_sources || []).join("、") || "--";
  drawLineChart("backtestChart", backtest.equity_curve || [1], "#2fc8ff");
  const rows = (backtest.trades || []).length
    ? backtest.trades.map(item => `
      <tr>
        <td>${item.date}</td>
        <td>${item.selected}</td>
        <td>${Number(item.turnover || 0).toFixed(3)}</td>
        <td>${Number(item.avg_confidence || 0).toFixed(2)}</td>
      </tr>
    `).join("")
    : `<tr><td colspan="4" class="muted">暂无调仓记录。</td></tr>`;
  if ($("backtestRows")) $("backtestRows").innerHTML = rows;
  if ($("backtestNote")) {
    $("backtestNote").textContent = `本次回测覆盖 ${metrics.days || 0} 个交易日，交易/调仓事件 ${metrics.trade_count || 0} 次，月均换手 ${Number(metrics.turnover_per_month || 0).toFixed(2)}。结果只用于策略初筛，不代表实盘收益。`;
  }
}

function renderDataHealth() {
  if (!dataHealth) return;
  const status = dataHealth.status || "待检测";
  const sources = dataHealth.sources || {};
  const sourceText = Object.entries(sources).map(([name, count]) => `${name}:${count}`).join("，") || "无";
  if ($("dataStatus")) {
    $("dataStatus").textContent = status;
    $("dataStatus").classList.toggle("success", status === "真实数据");
    $("dataStatus").classList.toggle("warn", status === "部分降级");
    $("dataStatus").classList.toggle("danger-soft", status === "备用数据");
  }
  if ($("dataHealthText")) $("dataHealthText").textContent = `${status}（${sourceText}）`;
}

function renderAdapterStatus() {
  const adapter = adapterState || {
    preferred: "ths",
    preferred_label: "同花顺客户端",
    live_trading_locked: true,
    status: {
      label: "同花顺客户端",
      available: true,
      connected: false,
      logged_in: false,
      message: "同花顺适配器待检测，实盘仍保持锁定。",
    },
  };
  const status = adapter.status || {};
  const connected = Boolean(status.connected);
  const available = Boolean(status.available);
  const locked = adapter.live_trading_locked !== false || status.live_trading_locked !== false;
  const label = adapter.preferred_label || status.label || "同花顺客户端";
  const message = status.message || "同花顺适配器待检测，实盘仍保持锁定。";

  if ($("adapterStatus")) {
    $("adapterStatus").textContent = locked
      ? (connected ? "同花顺已检测·实盘锁定" : "同花顺优先·未连接")
      : "同花顺实盘未锁定";
    $("adapterStatus").classList.toggle("success", connected && locked);
    $("adapterStatus").classList.toggle("warn", available && !connected && locked);
    $("adapterStatus").classList.toggle("danger-soft", !locked || !available);
  }
  if ($("adapterPreferred")) $("adapterPreferred").textContent = label;
  if ($("adapterConnected")) {
    $("adapterConnected").textContent = available ? (connected ? "已检测客户端" : "未检测客户端") : "当前不可用";
    $("adapterConnected").className = connected ? "green" : "amber";
  }
  if ($("adapterLogin")) {
    $("adapterLogin").textContent = status.logged_in ? "已验证" : "未验证";
    $("adapterLogin").className = status.logged_in ? "green" : "amber";
  }
  if ($("adapterLock")) {
    $("adapterLock").textContent = locked ? "实盘锁定" : "未锁定";
    $("adapterLock").className = locked ? "amber" : "red";
  }
  if ($("adapterMessage")) $("adapterMessage").textContent = message;
  if ($("adapterHealthText")) $("adapterHealthText").textContent = `${label}：${message}`;
}

function renderTerminal() {
  $("terminalLog").textContent = [
    "[15:28:31] 数据智能体：A股行情缓存更新完成",
    "[15:29:02] 因子智能体：技术指标与资金强度计算完成",
    "[15:29:40] 策略智能体：生成 8 条交易计划",
    "[15:30:10] 风控智能体：通过 5 条，拒绝 1 条，2 条进入人工确认",
    "[15:30:27] 执行智能体：模拟盘订单队列已创建",
    "[15:30:28] 人工确认：实盘锁定，等待人工确认",
  ].join("\n");
}

function applyAiMeta(meta = {}) {
  aiMeta = { ...aiMeta, ...meta };
  const online = aiMeta.mode === "online" || aiMeta.provider === "deepseek";
  const modeText = online ? (aiMeta.cached ? "DeepSeek 缓存" : "DeepSeek 在线") : "本地降级";
  const keyText = online ? "已配置" : "未配置或调用失败";
  if ($("modelName")) $("modelName").textContent = aiMeta.model || "本地规则解释器";
  if ($("modelMode")) $("modelMode").textContent = modeText;
  if ($("modelTime")) $("modelTime").textContent = aiMeta.generated_at || currentTime();
  if ($("modelStatus")) {
    $("modelStatus").textContent = online ? "模型在线" : "本地解释";
    $("modelStatus").classList.toggle("success", online);
    $("modelStatus").classList.toggle("warn", !online);
  }
  if ($("keyStatus")) $("keyStatus").textContent = keyText;
  if ($("aiSource")) $("aiSource").textContent = modeText;
}

function setPillTone(id, tone) {
  const el = $(id);
  if (!el) return;
  el.classList.remove("success", "warn", "danger-soft", "neutral", "ghost");
  if (tone) el.classList.add(tone);
}

function renderRuntimeState(data = {}) {
  const state = runtimeState || data.runtime_state || {
    run_mode: "paper",
    active_mode: data.paused ? "paused" : "paper",
    paper_order_generation: !data.paused,
    live_trading_locked: true,
    human_confirm_required: true,
    risk_veto_enabled: true,
    labels: {},
  };
  const labels = state.labels || {};
  if ($("modeLabel")) $("modeLabel").textContent = labels.mode || (data.paused ? "已暂停" : "模拟盘");
  if ($("observeMode")) $("observeMode").textContent = labels.observe || "观察模式";
  if ($("paperMode")) $("paperMode").textContent = labels.paper || (data.paused ? "模拟盘已暂停" : "模拟盘运行中");
  if ($("liveLock")) $("liveLock").textContent = labels.live_lock || "实盘锁定";
  if ($("humanApproval")) $("humanApproval").textContent = labels.human || "人工确认开启";
  if ($("riskVeto")) $("riskVeto").textContent = labels.risk || "风控一票否决";

  setPillTone("observeMode", state.run_mode === "observe" && !state.paused ? "success" : "ghost");
  setPillTone("paperMode", state.paused ? "warn" : (state.paper_order_generation ? "success" : "ghost"));
  setPillTone("liveLock", state.live_trading_locked ? "warn" : "danger-soft");
  setPillTone("humanApproval", state.human_confirm_required ? "success" : "danger-soft");
  setPillTone("riskVeto", state.risk_veto_enabled ? "danger-soft" : "warn");
}

function drawLineChart(id, values, color = "#28d884") {
  const svg = $(id);
  if (!svg) return;
  if (!Array.isArray(values) || values.length === 0) values = [1, 1];
  if (values.length === 1) values = [values[0], values[0]];
  const w = id === "backtestChart" ? 720 : 360;
  const h = id === "backtestChart" ? 310 : 130;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const pad = 24;
  const pts = values.map((v, i) => {
    const x = pad + (i / (values.length - 1)) * (w - pad * 2);
    const y = h - pad - ((v - min) / (max - min || 1)) * (h - pad * 2);
    return `${x.toFixed(1)},${y.toFixed(1)}`;
  }).join(" ");
  svg.innerHTML = `
    <defs>
      <linearGradient id="${id}-fill" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${color}" stop-opacity="0.28"/>
        <stop offset="100%" stop-color="${color}" stop-opacity="0"/>
      </linearGradient>
    </defs>
    ${[0,1,2,3].map(i => `<line x1="${pad}" x2="${w-pad}" y1="${pad + i*(h-pad*2)/3}" y2="${pad + i*(h-pad*2)/3}" stroke="rgba(135,167,184,.16)" />`).join("")}
    <polyline points="${pts}" fill="none" stroke="${color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
    <polygon points="${pad},${h-pad} ${pts} ${w-pad},${h-pad}" fill="url(#${id}-fill)"/>
  `;
}

function drawMiniKline() {
  const svg = $("miniKline");
  const bars = Array.from({ length: 42 }, (_, i) => 80 + Math.sin(i / 4) * 26 + Math.random() * 26);
  const candles = bars.map((v, i) => {
    const x = 24 + i * 14;
    const up = i % 3 !== 0;
    const y = 180 - v;
    return `<line x1="${x}" x2="${x}" y1="${y - 18}" y2="${y + 28}" stroke="${up ? "#ff5a56" : "#28d884"}"/>
      <rect x="${x - 4}" y="${up ? y : y - 8}" width="8" height="22" fill="${up ? "#ff5a56" : "#28d884"}" opacity=".8"/>`;
  }).join("");
  svg.innerHTML = `<g>${candles}</g><polyline points="24,180 600,92" stroke="#2fc8ff" stroke-width="2" opacity=".45"/>`;
}

function approveOrder(index) {
  if (!orders[index]) return;
  if (backendOnline && orderIds[index]) {
    postApi(`/api/orders/${orderIds[index]}/approve`).then(data => {
      if (data && data.dashboard) {
        applyDashboard(data.dashboard);
        log(`执行智能体 已同步后端模拟盘审批：订单 ${orderIds[index]}`);
      }
    }).catch(() => fallbackApproveOrder(index));
    return;
  }
  fallbackApproveOrder(index);
}

function fallbackApproveOrder(index) {
  orders[index][7] = "已执行(模拟盘)";
  audits.unshift([currentTime(), "人工确认 -> 执行", "通过", `${orders[index][1]} 已批准进入模拟盘执行，实盘仍保持锁定`]);
  log(`执行智能体 模拟盘执行订单：${orders[index][1]} ${orders[index][3]} ${orders[index][4]} 股`);
  renderOrders();
  renderAudit();
  renderPositions();
  renderFills();
}

function log(message) {
  const terminal = $("terminalLog");
  if (!terminal) return;
  terminal.textContent += `\n[${currentTime()}] ${message}`;
  terminal.scrollTop = terminal.scrollHeight;
}

async function api(path) {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function postApi(path, payload) {
  const options = { method: "POST" };
  if (payload) {
    options.headers = { "Content-Type": "application/json" };
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(`${API_BASE}${path}`, options);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function addSymbol() {
  const code = ($("symbolCode")?.value || "").trim();
  const name = ($("symbolName")?.value || "").trim();
  if (!/^\d{6}$/.test(code)) {
    log("设置 股票代码必须是 6 位数字");
    return;
  }
  try {
    const data = await postApi("/api/symbols/add", { code, name });
    if (data.dashboard) applyDashboard(data.dashboard);
    if ($("symbolCode")) $("symbolCode").value = "";
    if ($("symbolName")) $("symbolName").value = "";
    log(`设置 ${data.message || `已添加 ${code}`}，候选池已刷新`);
  } catch (error) {
    log(`设置 添加自选股失败：${error.message}`);
  }
}

async function removeSymbol(code) {
  try {
    const data = await postApi("/api/symbols/remove", { code });
    if (data.dashboard) applyDashboard(data.dashboard);
    log(`设置 ${data.message || `已移出 ${code}`}，候选池已刷新`);
  } catch (error) {
    log(`设置 移出自选股失败：${error.message}`);
  }
}

async function runBacktestFromUi() {
  const btn = $("runBacktest");
  if (btn) btn.textContent = "回测中...";
  try {
    const data = await postApi("/api/backtest/run");
    if (data.dashboard) applyDashboard(data.dashboard);
    else if (data.backtest) {
      backtest = data.backtest;
      renderBacktest();
    }
    log("回测引擎 已完成策略回测，指标和曲线已刷新");
  } catch (error) {
    log(`回测引擎 运行失败：${error.message}`);
  } finally {
    if (btn) btn.textContent = "运行回测";
  }
}

async function refreshAdapterStatus() {
  try {
    const data = await postApi("/api/adapter/status");
    if (data.dashboard) {
      applyDashboard(data.dashboard);
    } else if (data.adapter) {
      adapterState = data.adapter;
      renderAdapterStatus();
    }
    const message = data.adapter?.status?.message || data.dashboard?.adapter?.status?.message || "适配器状态已刷新";
    log(`交易适配器 ${message}`);
  } catch (error) {
    log(`交易适配器 检测失败：${error.message}`);
  }
}

async function refreshBrokerReadOnly() {
  try {
    const data = await postApi("/api/adapter/readonly");
    if (data.dashboard) {
      applyDashboard(data.dashboard);
    } else if (data.broker_readonly) {
      brokerReadOnly = data.broker_readonly;
      renderBrokerReadOnly();
    }
    const bridge = await api("/api/adapter/yh-bridge").catch(() => null);
    if (bridge?.yh_bridge) {
      yhBridge = bridge.yh_bridge;
      renderYhBridge();
    }
    const message = data.broker_readonly?.message || data.dashboard?.broker_readonly?.message || "同花顺只读状态已刷新";
    log(`同花顺只读 ${message}`);
  } catch (error) {
    log(`同花顺只读 刷新失败：${error.message}`);
  }
}

async function refreshWindowScan() {
  const btn = $("scanThsWindow");
  const oldText = btn ? btn.textContent : "";
  if (btn) {
    btn.textContent = "扫描中...";
    btn.disabled = true;
  }
  if ($("windowScanStatus")) {
    $("windowScanStatus").textContent = "扫描中";
    $("windowScanStatus").className = "amber";
  }
  if ($("windowScanMessage")) $("windowScanMessage").textContent = "正在扫描 Windows 可见窗口，请稍候...";
  try {
    const data = await postApi("/api/adapter/window-scan");
    if (data.dashboard) {
      applyDashboard(data.dashboard);
    } else if (data.window_scan) {
      windowScan = data.window_scan;
      renderWindowScan();
    }
    const message = data.window_scan?.message || data.dashboard?.window_scan?.message || "同花顺窗口扫描已刷新";
    log(`同花顺窗口扫描 ${message}`);
  } catch (error) {
    log(`同花顺窗口扫描 失败：${error.message}`);
  } finally {
    if (btn) {
      btn.textContent = oldText || "刷新扫描";
      btn.disabled = false;
    }
  }
}

async function refreshControlScan() {
  const btn = $("scanThsControls");
  const oldText = btn ? btn.textContent : "";
  if (btn) {
    btn.textContent = "扫描中...";
    btn.disabled = true;
  }
  if ($("controlScanStatus")) {
    $("controlScanStatus").textContent = "扫描中";
    $("controlScanStatus").className = "amber";
  }
  if ($("controlScanMessage")) $("controlScanMessage").textContent = "正在只读扫描同花顺窗口控件，请勿操作交易客户端...";
  try {
    const data = await postApi("/api/adapter/control-scan");
    if (data.control_scan) {
      controlScan = data.control_scan;
      renderControlScan();
    }
    const message = data.control_scan?.message || "同花顺控件扫描已刷新";
    log(`同花顺控件扫描 ${message}`);
  } catch (error) {
    log(`同花顺控件扫描 失败：${error.message}`);
  } finally {
    if (btn) {
      btn.textContent = oldText || "扫描控件";
      btn.disabled = false;
    }
  }
}

async function runOcrScan(expectedPage, btn) {
  const pageLabels = { funds: "资金股份", orders: "当日委托", fills: "当日成交" };
  const pageLabel = pageLabels[expectedPage] || "当前页";
  const captureButtons = Array.from(document.querySelectorAll(".ocr-capture-btn"));
  const oldText = btn ? btn.textContent : "";
  captureButtons.forEach(item => { item.disabled = true; });
  if (btn) btn.textContent = "采集中...";
  if ($("ocrScanStatus")) {
    $("ocrScanStatus").textContent = "采集中";
    $("ocrScanStatus").className = "amber";
  }
  if ($("ocrScanMessage")) $("ocrScanMessage").textContent = `正在只读截取同花顺交易窗口，请保持“${pageLabel}”页面可见。`;
  try {
    const data = await postApi("/api/adapter/ocr-scan", { expected_page: expectedPage });
    if (data.ocr_scan) {
      ocrScan = data.ocr_scan;
      renderOcrScan();
    }
    if (data.broker_readonly) {
      brokerReadOnly = data.broker_readonly;
      renderBrokerReadOnly();
    }
    if (data.dashboard) applyDashboard(data.dashboard);
    log(`同花顺截图识别 ${data.ocr_scan?.message || "采集完成"}`);
  } catch (error) {
    log(`同花顺截图识别 采集失败：${error.message}`);
  } finally {
    if (btn) btn.textContent = oldText || `采${pageLabel}`;
    captureButtons.forEach(item => { item.disabled = false; });
  }
}

async function refreshOcrScan() {
  try {
    const data = await api("/api/adapter/ocr-scan");
    if (data.ocr_scan) {
      ocrScan = data.ocr_scan;
      renderOcrScan();
    }
    log(`同花顺截图识别 ${data.ocr_scan?.message || "状态已刷新"}`);
  } catch (error) {
    log(`同花顺截图识别 刷新失败：${error.message}`);
  }
}

async function refreshOcrMapping() {
  try {
    const data = await api("/api/adapter/ocr-mapping");
    if (data.ocr_mapping) {
      ocrMapping = data.ocr_mapping;
      renderOcrMapping();
    }
  } catch (error) {
    log(`截图坐标校准 刷新失败：${error.message}`);
  }
}

async function refreshLiveWorkflow() {
  try {
    const data = await api("/api/live-workflow");
    if (data.live_workflow) {
      liveWorkflow = data.live_workflow;
      renderLiveWorkflow();
    }
  } catch (error) {
    log(`现场闭环 刷新失败：${error.message}`);
  }
}

async function runExecutionPreflight() {
  const button = $("runExecutionPreview");
  const select = $("executionPreviewOrder");
  const orderId = Number(select?.value || 0);
  if (!orderId) {
    log("实盘前检查 当前没有可检查的待审批订单");
    return;
  }
  const oldText = button?.textContent || "";
  if (button) {
    button.textContent = "生成中...";
    button.disabled = true;
  }
  try {
    const data = await postApi("/api/live-execution/preflight", { order_id: orderId });
    executionPreflight = data.preflight || null;
    executionPreview = data.preview || null;
    renderExecutionPreview();
    log(`实盘前检查 ${executionPreflight?.message || "已完成"}`);
  } catch (error) {
    log(`实盘前检查 失败：${error.message}`);
  } finally {
    if (button) {
      button.textContent = oldText || "运行检查";
      button.disabled = false;
    }
  }
}

async function startLiveShadowSession() {
  const button = $("startShadowSession");
  const orderId = Number($("executionPreviewOrder")?.value || 0);
  if (!orderId) {
    log("影子执行 当前没有可建立会话的待审批订单");
    return;
  }
  if (button) button.disabled = true;
  try {
    const data = await postApi("/api/live-execution/shadow/start", { order_id: orderId });
    liveShadowSessions = data.sessions || liveShadowSessions;
    renderLiveShadowSessions();
    refreshLiveWorkflow();
    log(`影子执行 会话 #${data.session?.id || "--"}：${data.session?.state || "已建立"}，未发送真实委托`);
  } catch (error) {
    log(`影子执行 建立失败：${error.message}`);
  } finally {
    if (button) button.disabled = false;
  }
}

async function reconcileLiveShadowSession() {
  const button = $("reconcileShadowSession");
  const orderId = Number($("executionPreviewOrder")?.value || 0);
  const session = liveShadowSessions.find(item => Number(item.order_id) === orderId) || liveShadowSessions[0];
  if (!session) {
    log("影子对账 尚无可对账的影子会话");
    return;
  }
  if (button) button.disabled = true;
  try {
    const data = await postApi("/api/live-execution/shadow/reconcile", { session_id: session.id });
    liveShadowSessions = data.sessions || liveShadowSessions;
    renderLiveShadowSessions();
    refreshLiveWorkflow();
    log(`影子对账 会话 #${session.id}：${data.session?.state || "已刷新"}，只读取委托与成交`);
  } catch (error) {
    log(`影子对账 失败：${error.message}`);
  } finally {
    if (button) button.disabled = false;
  }
}

async function reconcileAllLiveShadowSessions() {
  const button = $("reconcileAllShadowSessions");
  if (button) button.disabled = true;
  try {
    const data = await postApi("/api/live-execution/shadow/reconcile-all", {});
    liveShadowSessions = data.sessions || liveShadowSessions;
    renderLiveShadowSessions();
    refreshLiveWorkflow();
    log(`影子对账 已刷新 ${data.reconciled?.length || 0} 个非终态会话，未发送真实动作`);
  } catch (error) {
    log(`影子对账 批量刷新失败：${error.message}`);
  } finally {
    if (button) button.disabled = false;
  }
}

async function updateOcrMapping(action, values = {}) {
  try {
    const data = await postApi("/api/adapter/ocr-mapping", { action, ...values });
    if (data.ocr_mapping) {
      ocrMapping = data.ocr_mapping;
      renderOcrMapping();
      log(`截图坐标校准 ${data.ocr_mapping.message || "已更新"}`);
    }
  } catch (error) {
    log(`截图坐标校准 更新失败：${error.message}`);
  }
}

function setOcrCoordinateFromClick(event) {
  const image = $("ocrCalibrationImage");
  const select = $("ocrCalibrationTarget");
  if (!image || !select?.value || !image.getAttribute("src")) return;
  const rect = image.getBoundingClientRect();
  if (!rect.width || !rect.height) return;
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;
  if (x < 0 || y < 0 || x > rect.width || y > rect.height) return;
  updateOcrMapping("set", {
    target: select.value,
    x_ratio: x / rect.width,
    y_ratio: y / rect.height,
  });
}

async function refreshYhProbe() {
  try {
    const data = await api("/api/adapter/yh-probe");
    if (data.yh_probe) {
      yhProbe = data.yh_probe;
      renderYhProbe();
    }
    log(`远航 Python 验证 ${data.yh_probe?.message || "探针状态已刷新"}`);
  } catch (error) {
    log(`远航 Python 验证 刷新失败：${error.message}`);
  }
}

async function refreshYhBridge() {
  try {
    const data = await api("/api/adapter/yh-bridge");
    if (data.yh_bridge) {
      yhBridge = data.yh_bridge;
      renderYhBridge();
    }
    const readonly = await api("/api/adapter/readonly");
    if (readonly.broker_readonly) {
      brokerReadOnly = readonly.broker_readonly;
      renderBrokerReadOnly();
    }
    log(`远航只读桥接 ${data.yh_bridge?.message || "桥接状态已刷新"}`);
  } catch (error) {
    log(`远航只读桥接 刷新失败：${error.message}`);
  }
}

async function refreshYhBridgeInstall() {
  try {
    const data = await api("/api/adapter/yh-bridge/install");
    if (data.yh_bridge_install) {
      yhBridgeInstall = data.yh_bridge_install;
      renderYhBridgeInstall();
    }
    log(`远航桥接安装 ${data.yh_bridge_install?.message || "安装状态已刷新"}`);
  } catch (error) {
    log(`远航桥接安装 刷新失败：${error.message}`);
  }
}

function applyDashboard(data) {
  backendOnline = true;
  agents = data.agents || agents;
  tradePlans = (data.trade_plans || []).map(item => [
    item.code,
    item.name,
    item.direction,
    `${Number(item.target_weight || 0).toFixed(2)}%`,
    item.strategy,
    Number(item.confidence || 0),
    item.risk_result,
    item.status,
  ]);
  orderIds = [];
  orders = (data.orders || []).map(item => {
    orderIds.push(item.id);
    return [
      currentTime(),
      item.code,
      item.name,
      item.direction,
      item.quantity || 100,
      Number(item.confidence || 0),
      item.risk_result || "通过",
      item.status || "待审批",
    ];
  });
  audits = (data.audits || []).map(item => [item.time, item.chain, item.status, item.detail]);
  positions = data.positions || [];
  fills = data.fills || [];
  symbols = data.symbols || symbols;
  backtest = data.backtest || backtest;
  dataHealth = data.data_health || dataHealth;
  adapterState = data.adapter || adapterState;
  brokerReadOnly = data.broker_readonly || brokerReadOnly;
  windowScan = data.window_scan || windowScan;
  controlScan = data.control_scan || controlScan;
  ocrScan = data.ocr_scan || ocrScan;
  ocrMapping = data.ocr_mapping || ocrMapping;
  yhProbe = data.yh_probe || yhProbe;
  yhBridge = data.yh_bridge || yhBridge;
  yhBridgeInstall = data.yh_bridge_install || yhBridgeInstall;
  liveReadiness = data.live_readiness || liveReadiness;
  liveWorkflow = data.live_workflow || liveWorkflow;
  liveShadowSessions = data.live_shadow_sessions || liveShadowSessions;
  liveExecutionGuard = data.live_execution_guard || liveExecutionGuard;
  runtimeState = data.runtime_state || runtimeState;
  risks = data.risks || risks;
  candidates = (data.candidates || []).map((item, index) => [
    String(index + 1),
    item.code,
    item.name,
    String(Math.round(Number(item.confidence || 0) * 1000) / 10),
    Number(item.vol_ratio || 1) > 1.1 ? "强" : "中",
    item.selection,
    item.risk_result === "拒绝" ? "高" : "中",
  ]);
  aiCopy = data.ai_copy || aiCopy;
  applyAiMeta(data.ai_meta || {});
  $("aiCopy").textContent = aiCopy;
  if (data.account) {
    $("totalAsset").textContent = formatMoney(data.account.total_asset);
    if ($("cashValue")) $("cashValue").textContent = formatMoney(data.account.cash);
    if ($("marketValue")) $("marketValue").textContent = formatMoney(data.account.market_value);
    if ($("positionPct")) $("positionPct").textContent = `${Number(data.account.position_pct || 0).toFixed(2)}%`;
    if ($("totalPnl")) {
      $("totalPnl").textContent = formatSigned(data.account.total_pnl);
      applyPnlClass($("totalPnl"), data.account.total_pnl);
    }
    if ($("maxDrawdown")) $("maxDrawdown").textContent = `${Number(data.account.max_drawdown || 0).toFixed(2)}%`;
    if ($("equityValue")) $("equityValue").textContent = Number((data.account.total_asset || 0) / (data.account.initial_cash || 1)).toFixed(4);
    drawLineChart("equityChart", data.account.equity_curve || [1, 1.01, 1.02]);
  }
  if ($("versionLabel") && data.version) $("versionLabel").textContent = data.version;
  $("planDate").textContent = data.date || "--";
  $("statPlans").textContent = `计划 ${tradePlans.length}`;
  $("statPassed").textContent = `通过 ${tradePlans.filter(row => row[6] === "通过").length}`;
  $("statPending").textContent = `待审批 ${orders.filter(row => row[7] === "待审批").length}`;
  $("statRejected").textContent = `拒绝 ${tradePlans.filter(row => row[6] === "拒绝").length}`;
  $("panicBtn").textContent = data.paused ? "已暂停" : "一键暂停";
  $("panicBtn").classList.toggle("paused", Boolean(data.paused));
  renderAgents();
  renderTradePlans();
  renderOrders();
  renderAudit();
  renderRisks();
  renderCandidates();
  renderPositions();
  renderFills();
  renderSymbols();
  renderBacktest();
  renderDataHealth();
  renderAdapterStatus();
  renderBrokerReadOnly();
  renderWindowScan();
  renderControlScan();
  renderOcrScan();
  renderOcrMapping();
  renderYhProbe();
  renderYhBridgeInstall();
  renderYhBridge();
  renderLiveReadiness();
  renderLiveWorkflow();
  renderExecutionPreview();
  renderLiveShadowSessions();
  renderLiveExecutionGuard();
  renderRuntimeState(data);
}

async function loadDashboard() {
  try {
    const data = await api("/api/dashboard");
    applyDashboard(data);
    log("系统 已连接本地后端，当前交易计划来自 SQLite 与真实/备用行情数据");
  } catch (error) {
    backendOnline = false;
    log("系统 未连接本地后端，当前使用前端演示数据");
  }
}

function currentTime() {
  return new Date().toLocaleTimeString("zh-CN", { hour12: false });
}

function tick() {
  const now = new Date();
  $("systemTime").textContent = `系统时间：${now.toLocaleString("zh-CN", { hour12: false })}`;
  const elapsed = Math.floor((Date.now() - window.__startTime) / 1000);
  const h = String(Math.floor(elapsed / 3600)).padStart(2, "0");
  const m = String(Math.floor((elapsed % 3600) / 60)).padStart(2, "0");
  const s = String(elapsed % 60).padStart(2, "0");
  $("runtime").textContent = `${h}:${m}:${s}`;
}

function highlightPanel(panelId) {
  if (!panelId) return;
  document.querySelectorAll(".panel-focus").forEach(panel => panel.classList.remove("panel-focus"));
  const panel = $(panelId);
  if (!panel) return;
  panel.classList.add("panel-focus");
}

function showPage(page, message, panelId) {
  const target = $(`page-${page}`);
  const nav = document.querySelector(`.nav-item[data-page="${page}"]`);
  if (!target || !nav) return;
  document.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
  document.querySelectorAll(".page").forEach(p => p.classList.remove("page-active"));
  nav.classList.add("active");
  target.classList.add("page-active");
  if (message) log(message);
  if (panelId) highlightPanel(panelId);
}

function bindNavigation() {
  document.querySelectorAll(".nav-item").forEach(btn => {
    btn.addEventListener("click", () => {
      showPage(btn.dataset.page);
    });
  });
}

async function runTopAction(id) {
  if (!backendOnline) return null;
  const actions = {
    observeMode: ["/api/system/mode", { mode: "observe" }],
    paperMode: ["/api/system/mode", { mode: "paper" }],
    liveLock: ["/api/system/live-lock", { locked: false }],
    humanApproval: ["/api/system/human-confirm", { required: true }],
    riskVeto: ["/api/system/risk-veto", { enabled: true }],
  };
  const action = actions[id];
  if (!action) return null;
  if (topControlBusy) {
    log("系统控制 上一项控制仍在同步，请稍后再试");
    return null;
  }
  topControlBusy = true;
  const [path, payload] = action;
  try {
    const data = await postApi(path, payload);
    if (data.dashboard) applyDashboard(data.dashboard);
    if (data.message) log(`系统控制 ${data.ok === false ? "拒绝：" : ""}${data.message}`);
    return data;
  } finally {
    topControlBusy = false;
  }
}

function bindControls() {
  const topActions = [
    ["observeMode", "trading", "panel-trading-mode", "导航 已打开观察模式详情：只生成信号，不触发真实下单"],
    ["paperMode", "trading", "panel-paper-positions", "导航 已打开模拟盘详情：模拟盘可自动执行，实盘仍锁定"],
    ["liveLock", "trading", "panel-live-readiness", "导航 已打开实盘锁详情：真实下单总锁当前开启"],
    ["adapterStatus", "settings", "panel-ths-status", "导航 已打开同花顺适配器详情"],
    ["humanApproval", "overview", "panel-trade-plan", "导航 已打开人工确认详情"],
    ["riskVeto", "risk", "panel-risk-config", "导航 已打开风控一票否决详情"],
    ["dataStatus", "settings", "panel-data-source", "导航 已打开真实数据源详情"],
    ["modelStatus", "settings", "panel-model-config", "导航 已打开模型状态详情"],
  ];
  topActions.forEach(([id, page, panelId, message]) => {
    const el = $(id);
    if (el) el.addEventListener("click", async () => {
      showPage(page, message, panelId);
      try {
        await runTopAction(id);
      } catch (error) {
        log(`系统控制 ${id} 执行失败：${error.message}`);
      }
    });
  });

  $("panicBtn").addEventListener("click", () => {
    if (backendOnline) {
      postApi("/api/system/pause").then(data => {
        if (data && data.dashboard) applyDashboard(data.dashboard);
        log(`监控智能体 ${data.paused ? "触发一键暂停，停止新订单" : "解除暂停，恢复当前模式"}`);
      }).catch(() => {});
      return;
    }
    $("panicBtn").classList.toggle("paused");
    const paused = $("panicBtn").classList.contains("paused");
    $("panicBtn").textContent = paused ? "已暂停" : "一键暂停";
    $("paperMode").textContent = paused ? "模拟盘已暂停" : "模拟盘运行中";
    $("paperMode").classList.toggle("warn", paused);
    log(`监控智能体 ${paused ? "触发一键暂停，停止新订单" : "解除暂停，恢复模拟盘队列"}`);
  });
  $("haltTrading").addEventListener("click", () => log("风控智能体 已设置：暂停新开仓，仅允许平仓"));
  $("cancelAll").addEventListener("click", () => {
    if (backendOnline) {
      postApi("/api/orders/cancel-all").then(data => {
        if (data && data.dashboard) applyDashboard(data.dashboard);
      }).catch(() => {});
    }
    log("执行智能体 已发起模拟盘撤单请求，实盘仍锁定");
  });
  $("exportReport").addEventListener("click", () => log("报告智能体 已生成今日报告草稿：reports/daily/2026-06-16.md"));
  $("refreshAccount").addEventListener("click", () => {
    if (backendOnline) {
      postApi("/api/refresh").then(data => {
        if (data && data.dashboard) applyDashboard(data.dashboard);
      }).catch(error => log(`数据智能体 刷新失败：${error.message}`));
      return;
    }
    $("totalAsset").textContent = "1,033,420";
    log("监控智能体 已刷新模拟账户快照");
  });
  if ($("addSymbol")) $("addSymbol").addEventListener("click", addSymbol);
  if ($("symbolCode")) $("symbolCode").addEventListener("keydown", event => {
    if (event.key === "Enter") addSymbol();
  });
  if ($("symbolName")) $("symbolName").addEventListener("keydown", event => {
    if (event.key === "Enter") addSymbol();
  });
  if ($("runBacktest")) $("runBacktest").addEventListener("click", runBacktestFromUi);
  if ($("refreshAdapter")) $("refreshAdapter").addEventListener("click", refreshAdapterStatus);
  if ($("refreshBrokerReadOnly")) $("refreshBrokerReadOnly").addEventListener("click", refreshBrokerReadOnly);
  if ($("scanThsWindow")) $("scanThsWindow").addEventListener("click", refreshWindowScan);
  if ($("scanThsControls")) $("scanThsControls").addEventListener("click", refreshControlScan);
  document.querySelectorAll(".ocr-capture-btn").forEach(btn => {
    btn.addEventListener("click", () => runOcrScan(btn.dataset.ocrPage, btn));
  });
  if ($("workflowReconcileAll")) $("workflowReconcileAll").addEventListener("click", reconcileAllLiveShadowSessions);
  if ($("refreshOcrScan")) $("refreshOcrScan").addEventListener("click", refreshOcrScan);
  if ($("refreshOcrMapping")) $("refreshOcrMapping").addEventListener("click", refreshOcrMapping);
  if ($("ocrCalibrationStage")) $("ocrCalibrationStage").addEventListener("click", setOcrCoordinateFromClick);
  if ($("removeOcrCoordinate")) $("removeOcrCoordinate").addEventListener("click", () => {
    const target = $("ocrCalibrationTarget")?.value;
    if (target) updateOcrMapping("remove", { target });
  });
  if ($("clearOcrCoordinates")) $("clearOcrCoordinates").addEventListener("click", () => updateOcrMapping("clear_all"));
  if ($("runExecutionPreview")) $("runExecutionPreview").addEventListener("click", runExecutionPreflight);
  if ($("startShadowSession")) $("startShadowSession").addEventListener("click", startLiveShadowSession);
  if ($("reconcileShadowSession")) $("reconcileShadowSession").addEventListener("click", reconcileLiveShadowSession);
  if ($("reconcileAllShadowSessions")) $("reconcileAllShadowSessions").addEventListener("click", reconcileAllLiveShadowSessions);
  if ($("refreshYhProbe")) $("refreshYhProbe").addEventListener("click", refreshYhProbe);
  if ($("refreshYhBridgeInstall")) $("refreshYhBridgeInstall").addEventListener("click", refreshYhBridgeInstall);
  if ($("refreshYhBridge")) $("refreshYhBridge").addEventListener("click", refreshYhBridge);
}

function init() {
  window.__startTime = Date.now();
  renderAgents();
  renderTradePlans();
  renderOrders();
  renderAudit();
  renderRisks();
  renderCandidates();
  renderResearch();
  renderPositions();
  renderFills();
  renderSymbols();
  renderBacktest();
  renderDataHealth();
  renderAdapterStatus();
  renderBrokerReadOnly();
  renderWindowScan();
  renderControlScan();
  renderOcrScan();
  renderYhProbe();
  renderYhBridgeInstall();
  renderYhBridge();
  renderLiveReadiness();
  renderLiveWorkflow();
  renderExecutionPreview();
  renderLiveShadowSessions();
  renderLiveExecutionGuard();
  renderTerminal();
  $("aiCopy").textContent = aiCopy;
  applyAiMeta(aiMeta);
  drawLineChart("equityChart", [1.0, 1.01, 1.006, 1.018, 1.027, 1.019, 1.031, 1.028, 1.037, 1.0328]);
  drawLineChart("backtestChart", [1, 1.02, 1.01, 1.04, 1.07, 1.05, 1.11, 1.15, 1.12, 1.2, 1.23, 1.19, 1.28], "#2fc8ff");
  drawMiniKline();
  bindNavigation();
  bindControls();
  tick();
  setInterval(tick, 1000);
  loadDashboard();
}

init();
