// Charts read the design tokens rather than carrying their own palette, so a
// colour never exists in two places. One accent, one muted grey, one ink.
const CSS = getComputedStyle(document.documentElement);
const tok = (name, fallback) => (CSS.getPropertyValue(name).trim() || fallback);

const C = {
  ink: tok("--ink", "#e6e8ec"),
  muted: tok("--muted", "#8b919c"),
  accent: tok("--accent", "#5b9dff"),
  warn: tok("--warn", "#e5484d"),
  line: tok("--line", "#262a33"),
  wash: tok("--accent-wash", "rgba(91,157,255,0.12)"),
  muscle: tok("--s-muscle", "#5bc99e"),
};

function _data(id) {
  const el = document.getElementById("data-" + id);
  return el ? JSON.parse(el.textContent) : null;
}

// Home card preview (owner: "kilos down AND muscle up, same axes as it used
// to"): weight in ink on the journey axis with its dashed goal, muscle rising
// in its series colour on a hidden second axis — the two stories of the same
// recomposition, the shape he liked. Fat/water stay on /body.
function initSparks() {
  document.querySelectorAll('canvas[id^="spark-"]').forEach((cv) => {
    const id = cv.id.replace("spark-", "");
    const d = _data(id);
    if (!d) return;
    const goal = d.summary && d.summary.goal;
    const datasets = [
      { data: d.weight, borderColor: C.ink, borderWidth: 2, fill: false,
        pointRadius: 0, tension: 0.25, yAxisID: "y" },
      { data: d.muscle, borderColor: C.muscle, borderWidth: 1.5, fill: false,
        pointRadius: 0, tension: 0.25, yAxisID: "y2" },
    ];
    if (goal != null) {
      datasets.push({
        data: d.labels.map(() => goal), borderColor: C.accent, borderWidth: 1.5,
        borderDash: [4, 4], pointRadius: 0, fill: false, yAxisID: "y",
      });
    }
    // The y-domain is the JOURNEY (D15): [goal - 1, baseline + 1]. Position
    // means "how far along", the gap to the goal line is proportional to the
    // kilos left, and the slope stops steepening as the window narrows.
    const base = (d.summary && d.summary.weight && d.summary.weight.start) || Math.max(...d.weight);
    const lo = goal != null ? goal - 1 : Math.min(...d.weight) - 1;
    new Chart(cv, {
      type: "line",
      data: { labels: d.labels, datasets: datasets },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: false }, tooltip: { enabled: false } },
        scales: {
          x: { display: false },
          y: { display: false, min: lo, max: base + 1 },
          y2: { display: false, position: "right" },
        },
        elements: { line: { capBezierPoints: true } },
      },
    });
  });
}

// Learning curve: cumulative mastery M(%) over time — a continuously growing line whose
// y-axis AUTO-SCALES to the current range (not pinned 0–100). 100% is the eventual
// ceiling but isn't drawn until the data approaches it; `grace` keeps headroom so the
// growth always reads as a climbing line.
function initLearningChart(canvasId, dataId) {
  const cv = document.getElementById(canvasId);
  // NB: the learning JSON tag has the exact id `dataId` (e.g. "learn-math"), so read it
  // directly — do NOT use _data(), which prepends "data-" and would miss it.
  const el = document.getElementById(dataId);
  const d = el ? JSON.parse(el.textContent) : null;
  if (!cv || !d || !d.series) return;
  const labels = d.series.labels, vals = d.series.values;
  // Auto-scale: clamp just below the floor and a touch above the peak, never past 100.
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const pad = Math.max(0.5, (hi - lo) * 0.25);
  new Chart(cv, {
    type: "line",
    data: {
      labels: labels,
      datasets: [
        { label: "Mastery", data: vals, borderColor: C.accent, borderWidth: 2,
          fill: true, backgroundColor: C.wash, pointRadius: 2,
          pointBackgroundColor: C.accent, tension: 0.35 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) => `${c.parsed.y}% mastery` } },
      },
      scales: {
        x: { ticks: { color: C.muted, maxTicksLimit: 8 }, grid: { display: false } },
        y: { suggestedMin: Math.max(0, lo - pad), suggestedMax: Math.min(100, hi + pad),
             grace: "8%",
             ticks: { color: C.muted, callback: (v) => v + "%" }, grid: { color: C.line } },
      },
    },
  });
}

// Debt vs savings on /finance. Two lines against time: the number that must
// reach zero, and the floor being built under it. This initialiser was missing
// for the card's whole life — the canvas and the data were always on the page.
function initFinChart() {
  const cv = document.getElementById("fin-chart");
  const el = document.getElementById("fin-history");
  if (!cv || !el) return;
  const pts = JSON.parse(el.textContent);
  if (pts.length < 2) return;
  const eel = document.getElementById("fin-epoch");
  const epoch = eel ? JSON.parse(eel.textContent) : null;
  const epochLine = {
    id: "epochLine",
    afterDraw(chart) {
      if (!epoch) return;
      const xs = chart.scales.x, labels = chart.data.labels;
      const idx = labels.indexOf(epoch.date.slice(5));
      if (idx < 0) return;
      const x = xs.getPixelForValue(idx), { top, bottom } = chart.chartArea;
      const g = chart.ctx;
      g.save();
      g.strokeStyle = C.muted; g.setLineDash([3, 3]); g.lineWidth = 1;
      g.beginPath(); g.moveTo(x, top); g.lineTo(x, bottom); g.stroke();
      g.setLineDash([]);
      g.fillStyle = C.muted; g.font = "12px system-ui";
      g.textAlign = x > (xs.left + xs.width / 2) ? "right" : "left";
      const dt = new Date(epoch.date);
      g.fillText(dt.getDate() + " " + dt.toLocaleDateString("en-GB", { month: "short" }) +
                 " — " + epoch.label, x + (g.textAlign === "left" ? 4 : -4), top + 12);
      g.restore();
    },
  };
  new Chart(cv, {
    type: "line",
    plugins: [epochLine],
    data: {
      labels: pts.map((r) => r.date.slice(5)),
      datasets: [
        { label: "Owed", data: pts.map((r) => r.debt), borderColor: C.warn,
          borderWidth: 2, pointRadius: 3, pointBackgroundColor: C.warn, tension: 0.2 },
        { label: "Saved", data: pts.map((r) => r.savings), borderColor: C.accent,
          borderWidth: 2, pointRadius: 3, pointBackgroundColor: C.accent, tension: 0.2 },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (c) =>
          `${c.dataset.label}: CHF ${c.parsed.y.toLocaleString("de-CH",
            { minimumFractionDigits: 0, maximumFractionDigits: 0 })}` } },
      },
      scales: {
        x: { ticks: { color: C.muted, maxTicksLimit: 6 }, grid: { color: C.line } },
        y: { beginAtZero: true,
             ticks: { color: C.muted, maxTicksLimit: 5,
                      callback: (v) => v.toLocaleString("de-CH") },
             grid: { color: C.line } },
      },
    },
  });
}

// The distance line (D10): one 2px accent line asserting "from there to here",
// start value + date at the left endpoint, current at the right, no axes — a
// curve with axes would assert a trend four points cannot. The epoch rule (D6)
// marks it when the date falls in the span.
function initDistLine() {
  const cv = document.getElementById("dist-line");
  const el = document.getElementById("dist-data");
  if (!cv || !el) return;
  if (getComputedStyle(cv.parentElement).display === "none") return;
  const d = JSON.parse(el.textContent);
  const h = d.history || [];
  if (h.length < 2) return;
  const dpr = window.devicePixelRatio || 1;
  const W = cv.parentElement.clientWidth, H = cv.parentElement.clientHeight || 48;
  cv.width = W * dpr; cv.height = H * dpr;
  cv.style.width = W + "px"; cv.style.height = H + "px";
  const g = cv.getContext("2d");
  g.scale(dpr, dpr);
  const t0 = new Date(h[0].date).getTime();
  const t1 = Math.max(new Date(h[h.length - 1].date).getTime(),
                      d.epoch ? new Date(d.epoch.date).getTime() : 0);
  const v0 = h[0].debt, v1 = d.owed;
  const ml = 8, mr = 8, y0 = 14, y1 = H - 14;
  const X = (t) => ml + ((t - t0) / ((t1 - t0) || 1)) * (W - ml - mr);
  const Y = (v) => y0 + (1 - v / v0) * (y1 - y0);
  g.font = "12px system-ui"; g.textBaseline = "middle";
  // epoch first, under the line
  if (d.epoch) {
    const ex = X(new Date(d.epoch.date).getTime());
    g.strokeStyle = C.muted; g.setLineDash([3, 3]); g.lineWidth = 1;
    g.beginPath(); g.moveTo(ex, 6); g.lineTo(ex, H - 6); g.stroke();
    g.setLineDash([]);
    g.fillStyle = C.muted; g.textAlign = "right";
    const dt = new Date(d.epoch.date);
    g.fillText(dt.getDate() + " " + dt.toLocaleDateString("en-GB", { month: "short" }) +
               " — " + d.epoch.label, ex - 5, H - 10);
  }
  g.strokeStyle = C.accent; g.lineWidth = 2;
  g.beginPath();
  h.forEach((r, i) => { const x = X(new Date(r.date).getTime()), y = Y(r.debt);
                        i ? g.lineTo(x, y) : g.moveTo(x, y); });
  g.lineTo(X(new Date(h[h.length - 1].date).getTime()), Y(v1));
  g.stroke();
  const fmt = (v) => v.toLocaleString("de-CH", { maximumFractionDigits: 0 });
  // start label at the bottom-left, clear of the descending line; current value
  // rides just above the line's end
  g.fillStyle = C.muted; g.textAlign = "left";
  const dt0 = new Date(h[0].date);
  g.fillText(fmt(v0) + " · " + dt0.getDate() + " " +
             dt0.toLocaleDateString("en-GB", { month: "short" }), ml, H - 10);
  g.fillStyle = C.ink; g.textAlign = "right";
  g.fillText(fmt(v1), X(new Date(h[h.length - 1].date).getTime()), Y(v1) - 10);
}

// Full multi-series recomp chart on the /body page — the detail behind the card.
// Series separate by weight and dash pattern, not by inventing three more colours.
function initRecompChart(canvasId, dataId) {
  const cv = document.getElementById(canvasId);
  const d = _data(dataId);
  if (!cv || !d) return;
  const goal = d.summary && d.summary.goal;
  const datasets = [
    // weight on the default left axis "y" (kg)
    { label: "Weight", data: d.weight, borderColor: C.ink, backgroundColor: C.wash,
      borderWidth: 2, fill: true, pointRadius: 0, tension: 0.25, yAxisID: "y" },
  ];
  if (goal != null) {
    datasets.push({ label: "Goal", data: d.labels.map(() => goal), borderColor: C.accent,
                    borderWidth: 1.5, borderDash: [4, 4], pointRadius: 0, fill: false, yAxisID: "y" });
  }
  datasets.push(
    // composition on the right axis "y2" (%)
    { label: "Body fat", data: d.bodyfat, borderColor: C.accent, borderWidth: 2,
      pointRadius: 0, tension: 0.25, yAxisID: "y2" },
    { label: "Muscle", data: d.muscle, borderColor: C.accent, borderWidth: 1.5,
      borderDash: [6, 3], pointRadius: 0, tension: 0.25, yAxisID: "y2" },
    { label: "Water", data: d.water, borderColor: C.muted, borderWidth: 1.5,
      borderDash: [2, 3], pointRadius: 0, tension: 0.25, yAxisID: "y2" },
  );
  new Chart(cv, {
    type: "line",
    data: { labels: d.labels, datasets: datasets },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { labels: { color: C.muted, usePointStyle: true, boxHeight: 7 } },
        tooltip: { enabled: true },
      },
      scales: {
        x: { ticks: { color: C.muted, maxTicksLimit: 6 }, grid: { color: C.line } },
        y: { position: "left", title: { display: true, text: "kg", color: C.muted },
             ticks: { color: C.muted }, grid: { color: C.line } },
        y2: { position: "right", title: { display: true, text: "%", color: C.muted },
              ticks: { color: C.muted }, grid: { drawOnChartArea: false } },
      },
    },
  });
}
