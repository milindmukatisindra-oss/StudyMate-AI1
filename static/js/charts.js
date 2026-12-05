(function () {
  "use strict";

  if (typeof Chart === "undefined") return;

  Chart.defaults.color = "#94a3b8";
  Chart.defaults.borderColor = "rgba(148, 163, 184, 0.12)";
  Chart.defaults.font.family = "'Inter', system-ui, sans-serif";

  let weeklyChart = null;
  let compareChart = null;
  let categoryChart = null;

  function renderWeeklyChart(series) {
    const weeklyCanvas = document.getElementById("weeklyProgressChart");
    if (!weeklyCanvas || !Array.isArray(series)) return;

    if (weeklyChart) {
      weeklyChart.data.labels = series.map((d) => d.label);
      weeklyChart.data.datasets[0].data = series.map((d) => d.completed);
      weeklyChart.data.datasets[1].data = series.map((d) => d.pending);
      weeklyChart.update();
      return;
    }

    weeklyChart = new Chart(weeklyCanvas, {
      type: "bar",
      data: {
        labels: series.map((d) => d.label),
        datasets: [
          {
            label: "Completed",
            data: series.map((d) => d.completed),
            backgroundColor: "rgba(139, 92, 246, 0.84)",
            borderRadius: 6,
          },
          {
            label: "Pending",
            data: series.map((d) => d.pending),
            backgroundColor: "rgba(59, 130, 246, 0.36)",
            borderRadius: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "bottom" },
        },
        scales: {
          x: { stacked: true, grid: { display: false } },
          y: { stacked: true, beginAtZero: true, ticks: { stepSize: 1 } },
        },
      },
    });
  }

  function renderCompareChart(stats) {
    const compareCanvas = document.getElementById("weekComparisonChart");
    if (!compareCanvas || !stats) return;

    const values = [stats.prev_week.rate, stats.this_week.rate, stats.today.rate];
    if (compareChart) {
      compareChart.data.datasets[0].data = values;
      compareChart.update();
      return;
    }

    compareChart = new Chart(compareCanvas, {
      type: "bar",
      data: {
        labels: ["Previous Week", "This Week", "Today"],
        datasets: [
          {
            label: "Completion Rate (%)",
            data: values,
            backgroundColor: [
              "rgba(100, 116, 139, 0.65)",
              "rgba(99, 102, 241, 0.88)",
              "rgba(16, 185, 129, 0.85)",
            ],
            borderRadius: 8,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
        },
        scales: {
          y: { beginAtZero: true, max: 100, ticks: { callback: (v) => v + "%" } },
          x: { grid: { display: false } },
        },
      },
    });
  }

  function renderCategoryChart(categories) {
    const catCanvas = document.getElementById("categoryBreakdownChart");
    if (!catCanvas || !categories) return;

    const labels = Object.keys(categories).map((k) => k.charAt(0).toUpperCase() + k.slice(1));
    const totals = Object.values(categories).map((v) => (v.completed || 0) + (v.pending || 0));

    if (categoryChart) {
      categoryChart.data.labels = labels;
      categoryChart.data.datasets[0].data = totals;
      categoryChart.update();
      return;
    }

    categoryChart = new Chart(catCanvas, {
      type: "doughnut",
      data: {
        labels,
        datasets: [
          {
            data: totals,
            backgroundColor: [
              "rgba(139, 92, 246, 0.85)",
              "rgba(59, 130, 246, 0.85)",
              "rgba(16, 185, 129, 0.85)",
              "rgba(245, 158, 11, 0.85)",
              "rgba(6, 182, 212, 0.85)",
            ],
            borderWidth: 0,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "65%",
        plugins: {
          legend: { position: "bottom" },
        },
      },
    });
  }

  window.updateChartsFromStats = function (stats) {
    if (!stats) return;
    if (stats.daily_series) renderWeeklyChart(stats.daily_series);
    if (stats.prev_week && stats.this_week && stats.today) renderCompareChart(stats);
    if (stats.categories) renderCategoryChart(stats.categories);
  };

  if (window.PERSONA_STATS) {
    window.updateChartsFromStats(window.PERSONA_STATS);
  } else if (Array.isArray(window.PERSONA_DAILY_SERIES)) {
    renderWeeklyChart(window.PERSONA_DAILY_SERIES);
  }
})();
