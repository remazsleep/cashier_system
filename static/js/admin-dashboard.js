(function () {
  "use strict";

  const metricsScript = document.getElementById("initial-dashboard-metrics");
  if (!metricsScript || !window.Chart) return;

  let currentMetrics = JSON.parse(metricsScript.textContent);
  const charts = {};

  const palette = [
    "#2563eb",
    "#10b981",
    "#f59e0b",
    "#06b6d4",
    "#8b5cf6",
    "#ec4899",
    "#64748b",
    "#ef4444"
  ];

  function ensureNonEmptyPie(labels, values) {
    if (!labels || labels.length === 0) {
      return { labels: ["No Data Yet"], values: [0], empty: true };
    }
    return { labels: labels, values: values, empty: false };
  }

  function renderOrUpdateCharts(data) {
    const c = data.charts;

    // 1. Daily Sales
    if (!charts.daily) {
      charts.daily = new window.Chart(document.getElementById("dailySalesChart"), {
        type: "line",
        data: {
          labels: c.daily_sales.labels,
          datasets: [{
            label: "Daily Sales (AED)",
            data: c.daily_sales.values,
            borderColor: "#2563eb",
            backgroundColor: "rgba(37, 99, 235, 0.14)",
            fill: true,
            tension: 0.3,
            borderWidth: 2
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } }
        }
      });
    } else {
      charts.daily.data.labels = c.daily_sales.labels;
      charts.daily.data.datasets[0].data = c.daily_sales.values;
      charts.daily.update();
    }

    // 2. Monthly Sales
    if (!charts.monthly) {
      charts.monthly = new window.Chart(document.getElementById("monthlySalesChart"), {
        type: "bar",
        data: {
          labels: c.monthly_sales.labels,
          datasets: [{
            label: "Monthly Sales (AED)",
            data: c.monthly_sales.values,
            backgroundColor: "#10b981",
            borderRadius: 5
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } }
        }
      });
    } else {
      charts.monthly.data.labels = c.monthly_sales.labels;
      charts.monthly.data.datasets[0].data = c.monthly_sales.values;
      charts.monthly.update();
    }

    // 3. Sales by Category
    const catData = ensureNonEmptyPie(c.sales_by_category.labels, c.sales_by_category.values);
    if (!charts.category) {
      charts.category = new window.Chart(document.getElementById("salesByCategoryChart"), {
        type: "doughnut",
        data: {
          labels: catData.labels,
          datasets: [{
            data: catData.values,
            backgroundColor: catData.empty ? ["#e2e8f0"] : palette
          }]
        },
        options: { responsive: true, maintainAspectRatio: false }
      });
    } else {
      charts.category.data.labels = catData.labels;
      charts.category.data.datasets[0].data = catData.values;
      charts.category.data.datasets[0].backgroundColor = catData.empty ? ["#e2e8f0"] : palette;
      charts.category.update();
    }

    // 4. Best-Selling Products
    const prodLabels = c.best_selling_products.labels.length ? c.best_selling_products.labels : ["No Sales Yet"];
    const prodValues = c.best_selling_products.values.length ? c.best_selling_products.values : [0];
    if (!charts.products) {
      charts.products = new window.Chart(document.getElementById("bestProductsChart"), {
        type: "bar",
        data: {
          labels: prodLabels,
          datasets: [{
            label: "Sales (AED)",
            data: prodValues,
            backgroundColor: "#06b6d4",
            borderRadius: 5
          }]
        },
        options: {
          indexAxis: "y",
          responsive: true,
          maintainAspectRatio: false,
          scales: { x: { beginAtZero: true } }
        }
      });
    } else {
      charts.products.data.labels = prodLabels;
      charts.products.data.datasets[0].data = prodValues;
      charts.products.update();
    }

    // 5. Sales by Cashier
    const cashLabels = c.sales_by_cashier.labels.length ? c.sales_by_cashier.labels : ["No Cashier Sales"];
    const cashValues = c.sales_by_cashier.values.length ? c.sales_by_cashier.values : [0];
    if (!charts.cashiers) {
      charts.cashiers = new window.Chart(document.getElementById("salesByCashierChart"), {
        type: "bar",
        data: {
          labels: cashLabels,
          datasets: [{
            label: "Sales (AED)",
            data: cashValues,
            backgroundColor: "#8b5cf6",
            borderRadius: 5
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } }
        }
      });
    } else {
      charts.cashiers.data.labels = cashLabels;
      charts.cashiers.data.datasets[0].data = cashValues;
      charts.cashiers.update();
    }

    // 6. Revenue vs Expenses
    if (!charts.revExp) {
      charts.revExp = new window.Chart(document.getElementById("revenueVsExpensesChart"), {
        type: "bar",
        data: {
          labels: c.revenue_vs_expenses.labels,
          datasets: [
            {
              label: "Revenue (AED)",
              data: c.revenue_vs_expenses.revenue,
              backgroundColor: "#2563eb",
              borderRadius: 4
            },
            {
              label: "Expenses (AED)",
              data: c.revenue_vs_expenses.expenses,
              backgroundColor: "#ef4444",
              borderRadius: 4
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: { y: { beginAtZero: true } }
        }
      });
    } else {
      charts.revExp.data.labels = c.revenue_vs_expenses.labels;
      charts.revExp.data.datasets[0].data = c.revenue_vs_expenses.revenue;
      charts.revExp.data.datasets[1].data = c.revenue_vs_expenses.expenses;
      charts.revExp.update();
    }

    // 7. Payment Methods
    const payData = ensureNonEmptyPie(c.payment_methods.labels, c.payment_methods.values);
    if (!charts.payments) {
      charts.payments = new window.Chart(document.getElementById("paymentMethodsChart"), {
        type: "pie",
        data: {
          labels: payData.labels,
          datasets: [{
            data: payData.values,
            backgroundColor: payData.empty ? ["#e2e8f0"] : ["#10b981", "#2563eb", "#f59e0b", "#64748b"]
          }]
        },
        options: { responsive: true, maintainAspectRatio: false }
      });
    } else {
      charts.payments.data.labels = payData.labels;
      charts.payments.data.datasets[0].data = payData.values;
      charts.payments.data.datasets[0].backgroundColor = payData.empty ? ["#e2e8f0"] : ["#10b981", "#2563eb", "#f59e0b", "#64748b"];
      charts.payments.update();
    }
  }

  function updateKpiDom(data) {
    const k = data.kpis;
    const revEl = document.querySelector('[data-kpi-value="total_revenue"]');
    const profitEl = document.querySelector('[data-kpi-value="gross_profit"]');
    const revSub = document.querySelector('[data-kpi-subtext="total_revenue"]');
    const profitSub = document.querySelector('[data-kpi-subtext="gross_profit"]');
    const badge = document.getElementById("activeRangeBadge");
    const startInput = document.getElementById("startDateInput");
    const endInput = document.getElementById("endDateInput");

    if (revEl) revEl.textContent = "AED " + k.total_revenue;
    if (profitEl) profitEl.textContent = "AED " + k.gross_profit;
    if (revSub) revSub.textContent = "Period: " + data.filters.label;
    if (profitSub) profitSub.textContent = "Net sales minus cost (" + data.filters.label + ")";
    if (badge) badge.textContent = data.filters.label;
    if (startInput) startInput.value = data.filters.start_date;
    if (endInput) endInput.value = data.filters.end_date;
  }

  renderOrUpdateCharts(currentMetrics);

  const filterForm = document.getElementById("dashboardFilterForm");
  const presetSelect = document.getElementById("presetSelect");
  const startDateInput = document.getElementById("startDateInput");
  const endDateInput = document.getElementById("endDateInput");

  if (startDateInput && endDateInput && presetSelect) {
    [startDateInput, endDateInput].forEach(function (inp) {
      inp.addEventListener("change", function () {
        presetSelect.value = "custom";
      });
    });
  }

  if (filterForm) {
    filterForm.addEventListener("submit", function (event) {
      event.preventDefault();
      const params = new URLSearchParams(new FormData(filterForm));
      if (window.PosUI) window.PosUI.setLoading(true);

      fetch("/reports/api/admin-dashboard/?" + params.toString(), {
        headers: { "X-Requested-With": "XMLHttpRequest" }
      })
        .then(function (resp) {
          if (!resp.ok) throw new Error("Failed to load dashboard analytics");
          return resp.json();
        })
        .then(function (data) {
          currentMetrics = data;
          updateKpiDom(data);
          renderOrUpdateCharts(data);
        })
        .catch(function (err) {
          console.error(err);
        })
        .finally(function () {
          if (window.PosUI) window.PosUI.setLoading(false);
        });
    });
  }
})();