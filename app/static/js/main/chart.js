document.addEventListener("DOMContentLoaded", () => {
  const config = window.dashboardConfig;
  const initialData = JSON.parse(
    document.getElementById("dashboard-data").textContent,
  );
  const isDark = document.documentElement.classList.contains("dark");
  const textColor = isDark ? "#9ca3af" : "#6b7280";
  const transactionsEl = document.querySelector("#transactions-chart");
  const statusEl = document.querySelector("#queue-donut");

  const transactionsChart = new ApexCharts(transactionsEl, {
    series: [{ name: "Transactions", data: initialData.weekly.counts }],
    chart: {
      type: "line",
      height: 300,
      toolbar: { show: false },
      fontFamily: "inherit",
    },
    stroke: { curve: "smooth", width: 3 },
    markers: { size: 4, hover: { size: 6 } },
    dataLabels: { enabled: false },
    colors: ["#1c64f2"],
    xaxis: {
      categories: initialData.weekly.labels,
      labels: { style: { colors: textColor } },
      axisBorder: { show: false },
      axisTicks: { show: false },
    },
    yaxis: { labels: { style: { colors: textColor } } },
    grid: { borderColor: isDark ? "#374151" : "#e5e7eb", strokeDashArray: 4 },
    tooltip: { theme: isDark ? "dark" : "light" },
  });

  const statusChart = new ApexCharts(statusEl, {
    series: initialData.statuses.counts,
    labels: initialData.statuses.labels,
    chart: { type: "donut", height: 300, fontFamily: "inherit" },
    colors: ["#1c64f2", "#f59e0b", "#0e9f6e", "#f05252", "#8b5cf6", "#06b6d4"],
    legend: { position: "bottom", labels: { colors: textColor } },
    dataLabels: { enabled: true, style: { fontSize: "12px" } },
    stroke: { width: 2, colors: [isDark ? "#1f2937" : "#ffffff"] },
    tooltip: { theme: isDark ? "dark" : "light" },
    plotOptions: {
      pie: {
        donut: {
          size: "65%",
          labels: {
            show: true,
            total: {
              show: true,
              label: "Transactions",
              color: isDark ? "#e5e7eb" : "#111827",
            },
          },
        },
      },
    },
  });

  function renderRecentTransactions(items) {
    const body = document.getElementById("dashboard-recent-transactions");
    body.replaceChildren();

    if (!items.length) {
      const row = document.createElement("tr");
      const cell = document.createElement("td");
      cell.colSpan = 5;
      cell.className = "px-6 py-3 text-center";
      cell.textContent = "No transactions yet.";
      row.appendChild(cell);
      body.appendChild(row);
      return;
    }

    for (const item of items) {
      const row = document.createElement("tr");
      row.className = "bg-white dark:bg-gray-800";
      for (const value of [
        item.queue_no,
        item.window,
        item.client,
        item.status,
        item.created_at,
      ]) {
        const cell = document.createElement("td");
        cell.className = "px-6 py-3";
        cell.textContent = value;
        row.appendChild(cell);
      }
      body.appendChild(row);
    }
  }

  async function refreshDashboard() {
    const response = await fetch(config.apiUrl, {
      headers: { Accept: "application/json" },
      credentials: "same-origin",
    });
    if (!response.ok) {
      throw new Error(`Dashboard refresh failed (${response.status}).`);
    }

    const data = await response.json();
    document.getElementById("dashboard-total-transactions").textContent =
      data.totals.transactions;
    document.getElementById("dashboard-total-clients").textContent =
      data.totals.clients;
    document.getElementById("dashboard-completed-transactions").textContent =
      data.totals.completed;
    document.getElementById("dashboard-serving-transactions").textContent =
      data.totals.serving;
    await transactionsChart.updateOptions({
      xaxis: { categories: data.weekly.labels },
    });
    await transactionsChart.updateSeries([
      { name: "Transactions", data: data.weekly.counts },
    ]);
    await statusChart.updateOptions({ labels: data.statuses.labels });
    await statusChart.updateSeries(data.statuses.counts);
    renderRecentTransactions(data.recent);
  }

  function refreshWithErrorLogging() {
    refreshDashboard().catch((error) => {
      console.error("Could not refresh dashboard data.", error);
    });
  }

  transactionsChart.render();
  statusChart.render();

  let reconnectTimer;
  function connectDashboardSocket() {
    const socket = new WebSocket(config.websocketUrl);
    socket.addEventListener("open", refreshWithErrorLogging);
    socket.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.type === "dashboard_refresh") {
        refreshWithErrorLogging();
      }
    });
    socket.addEventListener("close", () => {
      window.clearTimeout(reconnectTimer);
      reconnectTimer = window.setTimeout(connectDashboardSocket, 5000);
    });
    socket.addEventListener("error", () => socket.close());
  }

  connectDashboardSocket();
  window.setInterval(refreshWithErrorLogging, 30000);
});
