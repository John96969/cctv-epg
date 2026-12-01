(function () {
  "use strict";

  const data = window.EPG_DATA;
  if (!data) {
    document.body.innerHTML = '<main class="wrap"><p style="padding:40px 0">未找到 data/data.js，请先运行 python epg/build.py。</p></main>';
    return;
  }

  const state = { group: "全部", query: "", channelId: null, day: null };
  const todayStamp = beijingToday();
  const channelStats = new Map();

  const el = {
    stats: document.getElementById("stats"),
    generatedAt: document.getElementById("generated-at"),
    rows: document.getElementById("channel-rows"),
    empty: document.getElementById("table-empty"),
    search: document.getElementById("search"),
    chips: document.getElementById("group-chips"),
    sources: document.getElementById("sources"),
    footerWindow: document.getElementById("footer-window"),
    modal: document.getElementById("modal"),
    modalTitle: document.getElementById("modal-title"),
    modalKicker: document.getElementById("modal-kicker"),
    modalSub: document.getElementById("modal-sub"),
    dayTabs: document.getElementById("day-tabs"),
    modalBody: document.getElementById("modal-body"),
    copyLink: document.getElementById("copy-link")
  };

  function pad(value) {
    return String(value).padStart(2, "0");
  }

  function beijingParts() {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Shanghai",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false
    }).formatToParts(new Date());
    const out = {};
    parts.forEach(function (part) { out[part.type] = part.value; });
    return out;
  }

  function beijingToday() {
    const parts = beijingParts();
    return parts.year + parts.month + parts.day;
  }

  function beijingNow() {
    const parts = beijingParts();
    const hour = parts.hour === "24" ? "00" : parts.hour;
    return parts.year + parts.month + parts.day + hour + parts.minute + "00";
  }

  function fmtClock(stamp) {
    if (!stamp || stamp.length < 12) return "--:--";
    return stamp.slice(8, 10) + ":" + stamp.slice(10, 12);
  }

  function fmtDate(stamp) {
    if (!stamp || stamp.length < 8) return "";
    return stamp.slice(4, 6) + "/" + stamp.slice(6, 8);
  }

  function fmtRange(start, stop) {
    if (!start || !stop) return "—";
    const sameDay = start.slice(0, 8) === stop.slice(0, 8);
    if (sameDay) return fmtClock(start) + " – " + fmtClock(stop);
    return fmtDate(start) + " " + fmtClock(start) + " – " + fmtDate(stop) + " " + fmtClock(stop);
  }

  function weekdayLabel(day) {
    const date = new Date(Date.UTC(Number(day.slice(0, 4)), Number(day.slice(4, 6)) - 1, Number(day.slice(6, 8))));
    return ["周日", "周一", "周二", "周三", "周四", "周五", "周六"][date.getUTCDay()];
  }

  function dayLabel(day) {
    const text = fmtDate(day) + " " + weekdayLabel(day);
    return day === todayStamp ? "今天 · " + text : text;
  }

  function number(value) {
    return Number(value || 0).toLocaleString("zh-CN");
  }

  function stampMinutes(stamp) {
    const year = Number(stamp.slice(0, 4));
    const month = Number(stamp.slice(4, 6));
    const day = Number(stamp.slice(6, 8));
    const hour = Number(stamp.slice(8, 10));
    const minute = Number(stamp.slice(10, 12));
    return Date.UTC(year, month - 1, day, hour, minute) / 60000;
  }

  function computeChannelStats(channel) {
    const programmes = channel.programmes || [];
    const todayProgrammes = programmes.filter(function (item) { return item.s.slice(0, 8) === todayStamp; });
    const gaps = [];
    for (let index = 1; index < todayProgrammes.length; index += 1) {
      const previous = todayProgrammes[index - 1];
      const current = todayProgrammes[index];
      const gapMinutes = stampMinutes(current.s) - stampMinutes(previous.e);
      if (gapMinutes > 1) gaps.push(gapMinutes);
    }
    const described = programmes.filter(function (item) { return item.d; }).length;
    const rate = programmes.length ? Math.round((described * 1000) / programmes.length) / 10 : 0;
    let status = "ok";
    if (!programmes.length) status = "no_data";
    else if (!todayProgrammes.length) status = "no_today";
    else if (gaps.length) status = "gap";
    return {
      total: programmes.length,
      today: todayProgrammes.length,
      described: described,
      rate: rate,
      gaps: gaps.length,
      maxGap: gaps.length ? Math.round(Math.max.apply(null, gaps)) : 0,
      status: status,
      first: programmes.length ? programmes[0].s : "",
      last: programmes.length ? programmes[programmes.length - 1].e : ""
    };
  }

  function statusView(status) {
    if (status === "no_data") return { text: "无数据", cls: "warn" };
    if (status === "no_today") return { text: "无今日节目", cls: "warn" };
    if (status === "gap") return { text: "有间隙", cls: "gap" };
    return { text: "正常", cls: "ok" };
  }

  function renderStats() {
    const totals = data.totals;
    const cards = [
      {
        label: "覆盖频道",
        value: totals.channels_with_data + '<small>/' + totals.channels_configured + "</small>",
        hint: "有节目数据的频道"
      },
      {
        label: "节目总数",
        value: number(totals.programmes),
        hint: "当前时间窗内"
      },
      {
        label: "描述覆盖率",
        value: totals.desc_rate + "<small>%</small>",
        hint: number(totals.desc) + " 条带描述"
      },
      {
        label: "今日节目",
        value: number(totals.today_programmes),
        hint: totals.channels_with_today + " 个频道有今日节目"
      },
      {
        label: "数据源",
        value: totals.sources_ok + '<small>/' + totals.sources_total + "</small>",
        hint: "本次构建成功"
      }
    ];
    el.stats.textContent = "";
    cards.forEach(function (card) {
      const node = document.createElement("div");
      node.className = "stat-card";
      const label = document.createElement("div");
      label.className = "stat-label";
      label.textContent = card.label;
      const value = document.createElement("div");
      value.className = "stat-value";
      value.innerHTML = card.value;
      const hint = document.createElement("div");
      hint.className = "stat-hint";
      hint.textContent = card.hint;
      node.append(label, value, hint);
      el.stats.append(node);
    });

    el.generatedAt.textContent = "数据更新于 " + data.generated_at + " · 时间窗 " + data.window.start + " ~ " + data.window.end;
    el.footerWindow.textContent = "数据窗口 " + data.window.start + " ~ " + data.window.end + " · 共 " + number(totals.programmes) + " 条节目";
  }

  function renderChips() {
    const groups = [{ name: "全部", count: data.channels.length }].concat(
      data.groups.map(function (group) { return { name: group.name, count: group.channels }; })
    );
    el.chips.textContent = "";
    groups.forEach(function (group) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "chip" + (state.group === group.name ? " active" : "");
      button.textContent = group.name + " " + group.count;
      button.addEventListener("click", function () {
        state.group = group.name;
        renderChips();
        renderTable();
      });
      el.chips.append(button);
    });
  }

  function renderTable() {
    const query = state.query.trim().toLowerCase();
    const rows = data.channels.filter(function (channel) {
      if (state.group !== "全部" && channel.group !== state.group) return false;
      if (!query) return true;
      return (channel.name + " " + channel.id).toLowerCase().indexOf(query) >= 0;
    });

    el.rows.textContent = "";
    rows.forEach(function (channel) {
      const stats = channelStats.get(channel.id);
      const row = document.createElement("tr");
      row.tabIndex = 0;
      row.addEventListener("click", function () { openChannel(channel.id); });
      row.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openChannel(channel.id);
        }
      });

      const nameCell = document.createElement("td");
      const name = document.createElement("span");
      name.className = "channel-name";
      name.textContent = channel.name;
      nameCell.append(name);
      if (channel.id !== channel.name) {
        const id = document.createElement("span");
        id.className = "channel-id";
        id.textContent = channel.id;
        nameCell.append(id);
      }

      const groupCell = document.createElement("td");
      const group = document.createElement("span");
      group.className = "group-tag " + (channel.group === "央视" ? "cctv" : "satellite");
      group.textContent = channel.group || "其他";
      groupCell.append(group);

      const totalCell = document.createElement("td");
      totalCell.className = "num num-val";
      totalCell.textContent = number(stats.total);

      const todayCell = document.createElement("td");
      todayCell.className = "num num-val";
      todayCell.textContent = number(stats.today);

      const descCell = document.createElement("td");
      descCell.className = "desc-cell";
      const bar = document.createElement("div");
      bar.className = "desc-bar";
      const fill = document.createElement("span");
      fill.style.width = Math.min(100, stats.rate) + "%";
      bar.append(fill);
      const descText = document.createElement("div");
      descText.className = "desc-text";
      descText.textContent = stats.rate + "% · " + number(stats.described) + "/" + number(stats.total);
      descCell.append(bar, descText);

      const rangeCell = document.createElement("td");
      rangeCell.className = "range";
      rangeCell.textContent = fmtRange(stats.first, stats.last);

      const statusCell = document.createElement("td");
      const view = statusView(stats.status);
      const status = document.createElement("span");
      status.className = "status " + view.cls;
      status.textContent = view.text;
      statusCell.append(status);

      row.append(nameCell, groupCell, totalCell, todayCell, descCell, rangeCell, statusCell);
      el.rows.append(row);
    });

    el.empty.hidden = rows.length > 0;
  }

  function renderSources() {
    el.sources.textContent = "";
    (data.sources || []).forEach(function (source) {
      const card = document.createElement("div");
      card.className = "source-card";

      const top = document.createElement("div");
      top.className = "source-top";
      const name = document.createElement("span");
      name.className = "source-name";
      name.textContent = source.source || source.name || "数据源";
      const badge = document.createElement("span");
      badge.className = "status " + (source.ok ? "ok" : "warn");
      badge.textContent = source.ok ? "正常" : "失败";
      top.append(name, badge);

      const note = document.createElement("div");
      note.className = "source-note";
      note.textContent = source.note || "";

      const stats = document.createElement("div");
      stats.className = "source-stats";
      const channels = document.createElement("span");
      channels.innerHTML = "频道 <b>" + number(source.matched_channels) + "</b>";
      const programmes = document.createElement("span");
      programmes.innerHTML = "节目 <b>" + number(source.matched_programmes) + "</b>";
      const elapsed = document.createElement("span");
      elapsed.innerHTML = "耗时 <b>" + (source.elapsed_ms ? (source.elapsed_ms / 1000).toFixed(1) + "s" : "—") + "</b>";
      stats.append(channels, programmes, elapsed);

      const age = document.createElement("div");
      age.className = "source-age";
      if (source.ok) {
        age.textContent = "最近成功：" + (source.last_success || "").replace("T", " ").slice(0, 16);
      } else {
        age.textContent = "最近成功：" + ((source.last_success || "").replace("T", " ").slice(0, 16) || "无") + " · " + (source.error || "未知错误");
        age.style.color = "var(--danger)";
      }

      card.append(top, note, stats, age);
      el.sources.append(card);
    });
  }

  function openChannel(channelId) {
    const channel = data.channels.find(function (item) { return item.id === channelId; });
    if (!channel) return;
    state.channelId = channelId;
    state.day = null;

    const stats = channelStats.get(channelId);
    el.modalKicker.textContent = channel.group + " · " + channel.id;
    el.modalTitle.textContent = channel.name;
    el.modalSub.textContent = stats.total + " 条节目 · 描述覆盖 " + stats.rate + "% · 今日 " + stats.today + " 条" +
      (stats.gaps ? " · " + stats.gaps + " 处间隙（最大 " + stats.maxGap + " 分钟）" : "");

    const days = uniqueDays(channel.programmes);
    if (days.indexOf(todayStamp) >= 0) state.day = todayStamp;
    else state.day = days[0] || todayStamp;

    renderDayTabs();
    renderProgrammes();
    el.modal.hidden = false;
    document.body.style.overflow = "hidden";
    el.modalBody.scrollTop = 0;
  }

  function uniqueDays(programmes) {
    const days = [];
    programmes.forEach(function (item) {
      const day = item.s.slice(0, 8);
      if (days.indexOf(day) < 0) days.push(day);
    });
    return days.sort();
  }

  function renderDayTabs() {
    const channel = data.channels.find(function (item) { return item.id === state.channelId; });
    const days = uniqueDays(channel.programmes);
    el.dayTabs.textContent = "";
    days.forEach(function (day) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "day-tab" + (state.day === day ? " active" : "");
      button.textContent = dayLabel(day);
      button.addEventListener("click", function () {
        state.day = day;
        renderDayTabs();
        renderProgrammes();
        el.modalBody.scrollTop = 0;
      });
      el.dayTabs.append(button);
    });
  }

  function renderProgrammes() {
    const channel = data.channels.find(function (item) { return item.id === state.channelId; });
    const programmes = channel.programmes.filter(function (item) { return item.s.slice(0, 8) === state.day; });
    const now = beijingNow();
    el.modalBody.textContent = "";

    if (!programmes.length) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = "这一天没有节目数据。";
      el.modalBody.append(empty);
      return;
    }

    programmes.forEach(function (item) {
      const row = document.createElement("div");
      row.className = "programme";
      if (state.day === todayStamp && now >= item.s && now < item.e) row.classList.add("now");

      const time = document.createElement("div");
      time.className = "programme-time";
      const start = document.createElement("b");
      start.textContent = fmtClock(item.s);
      const end = document.createElement("span");
      end.textContent = "– " + fmtClock(item.e);
      time.append(start, end);

      const main = document.createElement("div");
      main.className = "programme-main";
      const title = document.createElement("div");
      title.className = "programme-title";
      const titleText = document.createElement("span");
      titleText.textContent = item.t;
      title.append(titleText);
      if (state.day === todayStamp && now >= item.s && now < item.e) {
        const tag = document.createElement("span");
        tag.className = "now-tag";
        tag.textContent = "正在播出";
        title.append(tag);
      }

      const desc = document.createElement("div");
      desc.className = "programme-desc" + (item.d ? "" : " empty-desc");
      desc.textContent = item.d || "暂无描述";
      main.append(title, desc);
      row.append(time, main);
      el.modalBody.append(row);
    });
  }

  function closeModal() {
    el.modal.hidden = true;
    document.body.style.overflow = "";
    state.channelId = null;
    state.day = null;
  }

  el.search.addEventListener("input", function (event) {
    state.query = event.target.value;
    renderTable();
  });

  document.getElementById("modal-close").addEventListener("click", closeModal);
  el.modal.addEventListener("click", function (event) {
    if (event.target.hasAttribute("data-close")) closeModal();
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !el.modal.hidden) closeModal();
  });

  el.copyLink.addEventListener("click", function () {
    const url = new URL("data/epg.xml.gz", window.location.href).href;
    const done = function () {
      const old = el.copyLink.textContent;
      el.copyLink.textContent = "已复制";
      window.setTimeout(function () { el.copyLink.textContent = old; }, 1400);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(url).then(done).catch(function () {
        window.prompt("复制订阅地址", url);
      });
    } else {
      window.prompt("复制订阅地址", url);
    }
  });

  data.channels.forEach(function (channel) {
    channelStats.set(channel.id, computeChannelStats(channel));
  });

  renderStats();
  renderChips();
  renderTable();
  renderSources();

  const initialChannel = new URLSearchParams(window.location.search).get("channel");
  if (initialChannel) openChannel(initialChannel);
})();
