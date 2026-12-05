document.addEventListener("DOMContentLoaded", () => {
  const owners = JSON.parse(
    document.getElementById("performance-owners").textContent,
  );
  const counts = JSON.parse(
    document.getElementById("performance-counts").textContent,
  );
  const isDark = document.documentElement.classList.contains("dark");
  const textColor = isDark ? "#9ca3af" : "#6b7280";

  new ApexCharts(document.querySelector("#performance-chart"), {
    series: [{ name: "Served", data: counts }],
    chart: {
      type: "bar",
      height: Math.max(320, owners.length * 48),
      toolbar: { show: false },
      fontFamily: "inherit",
    },
    colors: ["#1c64f2"],
    plotOptions: {
      bar: { horizontal: true, borderRadius: 4, barHeight: "60%" },
    },
    dataLabels: { enabled: true, style: { colors: ["#ffffff"] } },
    xaxis: {
      categories: owners,
      labels: { style: { colors: textColor } },
      axisBorder: { show: false },
      axisTicks: { show: false },
    },
    yaxis: {
      min: 0,
      forceNiceScale: true,
      labels: { style: { colors: textColor } },
    },
    grid: { borderColor: isDark ? "#374151" : "#e5e7eb", strokeDashArray: 4 },
    tooltip: { theme: isDark ? "dark" : "light" },
  }).render();
});
