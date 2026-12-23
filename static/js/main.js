(() => {
  'use strict';

  const state = {
    collegeId: 'iiit_delhi',
    currentRange: '90d',
    historicalChart: null,
    forecastChart: null,
    metrics: null
  };

  // DOM Elements
  const campusSubtitle = document.getElementById('campus-subtitle');
  const collegeSelectorWrap = document.getElementById('college-selector-wrap');
  const collegeSelect = document.getElementById('college-select');

  const latestKwhValue = document.getElementById('latest-kwh-value');
  const latestKwhDate = document.getElementById('latest-kwh-date');
  const latestSourceBadge = document.getElementById('latest-source-badge');
  const avg7dValue = document.getElementById('avg-7d-value');
  const avg30dValue = document.getElementById('avg-30d-value');

  const filterButtons = document.querySelectorAll('.filter-btn');
  const historicalCanvas = document.getElementById('historical-chart');
  const forecastCanvas = document.getElementById('forecast-chart');

  const predictionForm = document.getElementById('prediction-form');
  const dateInput = document.getElementById('prediction-date');
  const kwhInput = document.getElementById('today-kwh');
  const formError = document.getElementById('form-error');
  const predictBtn = document.getElementById('predict-btn');
  const predictSpinner = document.getElementById('predict-spinner');
  const predictBtnText = document.getElementById('predict-btn-text');

  const resultsEmpty = document.getElementById('results-empty');
  const resultsContent = document.getElementById('results-content');
  const tomorrowKwh = document.getElementById('tomorrow-kwh');
  const tomorrowMeta = document.getElementById('tomorrow-meta');
  const tomorrowDelta = document.getElementById('tomorrow-delta');
  const weeklyTotalKwh = document.getElementById('weekly-total-kwh');
  const weeklyAvgMeta = document.getElementById('weekly-avg-meta');
  const weeklyRangeMeta = document.getElementById('weekly-range-meta');
  const forecastTableBody = document.getElementById('forecast-table-body');

  const recStatusBadge = document.getElementById('rec-status-badge');
  const recEmpty = document.getElementById('rec-empty');
  const recContent = document.getElementById('rec-content');
  const recMessage = document.getElementById('rec-message');
  const recAction = document.getElementById('rec-action');
  const recWeeklyInsight = document.getElementById('rec-weekly-insight');

  const modelInfoDialog = document.getElementById('model-info-dialog');
  const openModelInfoBtn = document.getElementById('open-model-info-btn');
  const footerModelInfoBtn = document.getElementById('footer-model-info-btn');
  const closeModelInfoBtn = document.getElementById('close-model-info-btn');

  function formatNumber(val, decimals = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '--';
    return Number(val).toLocaleString('en-IN', {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals
    });
  }

  function showFormError(message) {
    formError.textContent = message;
    formError.hidden = false;
    kwhInput.setAttribute('aria-invalid', 'true');
  }

  function clearFormError() {
    formError.textContent = '';
    formError.hidden = true;
    kwhInput.removeAttribute('aria-invalid');
  }

  function setLoading(isLoading) {
    predictBtn.disabled = isLoading;
    predictSpinner.hidden = !isLoading;
    predictBtnText.textContent = isLoading ? 'Generating Forecast...' : 'Predict Energy Consumption';
  }

  function populateModelInfo(collegeName, metrics) {
    if (!metrics) return;
    document.getElementById('info-dataset-name').textContent = collegeName || 'IIIT Delhi';
    document.getElementById('info-mae').textContent = `${formatNumber(metrics.mae, 2)} kWh`;
    document.getElementById('info-rmse').textContent = `${formatNumber(metrics.rmse, 2)} kWh`;
    document.getElementById('info-r2').textContent = formatNumber(metrics.r2, 4);
    document.getElementById('info-mape').textContent = `${formatNumber(metrics.mape, 2)}%`;
    document.getElementById('info-accuracy').textContent = `${formatNumber(metrics.accuracy, 2)}%`;
  }

  async function loadColleges() {
    const res = await fetch('/api/colleges');
    if (!res.ok) throw new Error('Unable to load registered datasets.');
    const data = await res.json();
    const colleges = data.colleges || [];

    if (colleges.length === 0) {
      throw new Error('No registered campus datasets found.');
    }

    state.collegeId = colleges[0].college_id;

    if (colleges.length > 1) {
      collegeSelect.innerHTML = '';
      colleges.forEach((c) => {
        const opt = document.createElement('option');
        opt.value = c.college_id;
        opt.textContent = c.college_name;
        collegeSelect.appendChild(opt);
      });
      collegeSelectorWrap.hidden = false;
    } else {
      collegeSelectorWrap.hidden = true;
    }
  }

  async function loadCollegeDetails(collegeId) {
    const res = await fetch(`/api/college/${encodeURIComponent(collegeId)}/details`);
    if (!res.ok) throw new Error('Failed to load campus overview.');
    const data = await res.json();

    const college = data.college || {};
    campusSubtitle.textContent = `${college.full_name || college.college_name} (${college.location || ''})`;

    if (dateInput && data.current_date && !dateInput.value) {
      dateInput.value = data.current_date;
    }

    // Latest recorded consumption: prefer today's or latest manual SQLite entry if present, otherwise latest historical dataset record
    const liveHistory = data.live_history || [];
    const latestLive = liveHistory.length > 0 ? liveHistory[liveHistory.length - 1] : null;
    const latestHist = data.latest_historical || null;

    if (latestLive) {
      latestKwhValue.textContent = `${formatNumber(latestLive.energy_kwh, 2)} kWh`;
      latestKwhDate.textContent = `Recorded on ${latestLive.date}`;
      latestSourceBadge.textContent = 'Manual Entry';
      latestSourceBadge.className = 'source-badge is-manual';
    } else if (latestHist) {
      latestKwhValue.textContent = `${formatNumber(latestHist.energy_kwh, 2)} kWh`;
      latestKwhDate.textContent = `Dataset date: ${latestHist.date}`;
      latestSourceBadge.textContent = 'Historical Dataset';
      latestSourceBadge.className = 'source-badge';
    } else {
      latestKwhValue.textContent = '-- kWh';
      latestKwhDate.textContent = 'No recorded reading available';
      latestSourceBadge.textContent = 'Unavailable';
      latestSourceBadge.className = 'source-badge';
    }

    const averages = data.averages || {};
    avg7dValue.textContent = `${formatNumber(averages.average_7, 2)} kWh`;
    avg30dValue.textContent = `${formatNumber(averages.average_30, 2)} kWh`;

    state.metrics = data.metrics || null;
    populateModelInfo(college.college_name, state.metrics);
  }

  async function loadHistoricalChart(collegeId, range) {
    const res = await fetch(`/api/college/${encodeURIComponent(collegeId)}/training-history?range=${encodeURIComponent(range)}`);
    if (!res.ok) throw new Error('Failed to load historical consumption data.');
    const data = await res.json();
    const series = data.training_series || [];

    const labels = series.map((item) => item.date);
    const values = series.map((item) => Number(item.Energy_kWh));

    if (state.historicalChart) {
      state.historicalChart.destroy();
      state.historicalChart = null;
    }

    const ctx = historicalCanvas.getContext('2d');
    state.historicalChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Daily Consumption (kWh)',
            data: values,
            borderColor: '#0f766e',
            backgroundColor: 'rgba(15, 118, 110, 0.08)',
            borderWidth: 2,
            fill: true,
            pointRadius: series.length > 120 ? 0 : 2,
            pointHoverRadius: 4,
            tension: 0.2
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: 'index',
          intersect: false
        },
        plugins: {
          legend: {
            display: false
          },
          tooltip: {
            callbacks: {
              label: (context) => `${formatNumber(context.parsed.y, 2)} kWh`
            }
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              maxTicksLimit: 8,
              color: '#64748b'
            }
          },
          y: {
            beginAtZero: false,
            grid: { color: '#e2e8f0' },
            ticks: {
              color: '#64748b',
              callback: (value) => `${value} kWh`
            }
          }
        }
      }
    });
  }

  function renderForecastChart(forecastItems) {
    const labels = forecastItems.map((item) => `${item.day.slice(0, 3)} (${item.date.slice(5)})`);
    const values = forecastItems.map((item) => Number(item.prediction_kwh));

    if (state.forecastChart) {
      state.forecastChart.destroy();
      state.forecastChart = null;
    }

    const ctx = forecastCanvas.getContext('2d');
    state.forecastChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels,
        datasets: [
          {
            label: 'Predicted Consumption (kWh)',
            data: values,
            borderColor: '#0f766e',
            backgroundColor: 'rgba(15, 118, 110, 0.1)',
            borderWidth: 2.5,
            fill: true,
            pointRadius: 4,
            pointBackgroundColor: '#0f766e',
            tension: 0.25
          }
        ]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label: (context) => `${formatNumber(context.parsed.y, 2)} kWh`
            }
          }
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: { color: '#64748b' }
          },
          y: {
            beginAtZero: false,
            grid: { color: '#e2e8f0' },
            ticks: {
              color: '#64748b',
              callback: (value) => `${value} kWh`
            }
          }
        }
      }
    });
  }

  function renderPredictionResults(payload) {
    const { today, tomorrow, forecast, summary, recommendation } = payload;

    resultsEmpty.hidden = true;
    resultsContent.hidden = false;

    tomorrowKwh.textContent = `${formatNumber(tomorrow.prediction_kwh, 2)} kWh`;
    tomorrowMeta.textContent = `${tomorrow.day}, ${tomorrow.date}`;

    if (today && today.energy_kwh > 0) {
      const diffPct = ((tomorrow.prediction_kwh - today.energy_kwh) / today.energy_kwh) * 100;
      const sign = diffPct >= 0 ? '+' : '';
      tomorrowDelta.textContent = `${sign}${diffPct.toFixed(1)}% compared to entered consumption`;
    } else {
      tomorrowDelta.textContent = '';
    }

    weeklyTotalKwh.textContent = `${formatNumber(summary.weekly_total, 2)} kWh`;
    weeklyAvgMeta.textContent = `Daily avg: ${formatNumber(summary.weekly_average, 2)} kWh`;
    weeklyRangeMeta.textContent = `Peak: ${formatNumber(summary.peak_value, 2)} kWh | Low: ${formatNumber(summary.lowest_value, 2)} kWh`;

    renderForecastChart(forecast);

    forecastTableBody.innerHTML = '';
    forecast.forEach((item) => {
      const tr = document.createElement('tr');
      const dayTh = document.createElement('th');
      dayTh.scope = 'row';
      dayTh.textContent = item.day;

      const dateTd = document.createElement('td');
      dateTd.textContent = item.date;

      const valTd = document.createElement('td');
      valTd.textContent = `${formatNumber(item.prediction_kwh, 2)} kWh`;

      tr.appendChild(dayTh);
      tr.appendChild(dateTd);
      tr.appendChild(valTd);
      forecastTableBody.appendChild(tr);
    });

    // Recommendation section
    if (recommendation) {
      recEmpty.hidden = true;
      recContent.hidden = false;
      recStatusBadge.hidden = false;
      recStatusBadge.textContent = recommendation.status;
      recStatusBadge.className = `status-badge status-${recommendation.status}`;
      recMessage.textContent = recommendation.message;
      recAction.textContent = recommendation.suggested_action;
      recWeeklyInsight.textContent = recommendation.weekly_insight || '';
    }
  }

  function validateInputs() {
    const dateVal = dateInput.value.trim();
    const kwhRaw = kwhInput.value.trim();

    if (!dateVal) {
      showFormError('Please select a valid date.');
      dateInput.focus();
      return null;
    }

    if (kwhRaw === '') {
      showFormError("Please enter today's energy consumption in kWh.");
      kwhInput.focus();
      return null;
    }

    const kwhNum = Number(kwhRaw);
    if (!Number.isFinite(kwhNum) || kwhNum < 0) {
      showFormError('Energy consumption must be a non-negative number.');
      kwhInput.focus();
      return null;
    }

    clearFormError();
    return { date: dateVal, today_kwh: kwhNum };
  }

  // Event Listeners
  filterButtons.forEach((btn) => {
    btn.addEventListener('click', () => {
      const range = btn.dataset.range;
      if (!range || range === state.currentRange) return;

      state.currentRange = range;
      filterButtons.forEach((b) => {
        const active = b === btn;
        b.classList.toggle('is-active', active);
        b.setAttribute('aria-pressed', String(active));
      });

      loadHistoricalChart(state.collegeId, range).catch((err) => {
        console.error(err);
      });
    });
  });

  if (collegeSelect) {
    collegeSelect.addEventListener('change', async () => {
      state.collegeId = collegeSelect.value;
      await Promise.all([
        loadCollegeDetails(state.collegeId),
        loadHistoricalChart(state.collegeId, state.currentRange)
      ]);
    });
  }

  kwhInput.addEventListener('input', () => {
    if (!formError.hidden) {
      clearFormError();
    }
  });

  predictionForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const payload = validateInputs();
    if (!payload) return;

    setLoading(true);
    try {
      const res = await fetch(`/api/college/${encodeURIComponent(state.collegeId)}/predict`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const data = await res.json();
      if (!res.ok) {
        showFormError(data.error || 'Prediction failed. Please check your input and try again.');
        return;
      }

      renderPredictionResults(data);
      // Refresh overview cards so Latest Recorded Consumption and averages reflect the saved reading
      loadCollegeDetails(state.collegeId).catch((err) => console.error(err));
    } catch (err) {
      showFormError('Unable to reach the forecasting server. Please try again.');
    } finally {
      setLoading(false);
    }
  });

  // Model Info Dialog
  function openModelDialog() {
    if (modelInfoDialog && typeof modelInfoDialog.showModal === 'function') {
      modelInfoDialog.showModal();
    }
  }

  if (openModelInfoBtn) openModelInfoBtn.addEventListener('click', openModelDialog);
  if (footerModelInfoBtn) footerModelInfoBtn.addEventListener('click', openModelDialog);
  if (closeModelInfoBtn) {
    closeModelInfoBtn.addEventListener('click', () => modelInfoDialog.close());
  }
  if (modelInfoDialog) {
    modelInfoDialog.addEventListener('click', (e) => {
      if (e.target === modelInfoDialog) {
        modelInfoDialog.close();
      }
    });
  }

  // Initial Load
  async function init() {
    try {
      await loadColleges();
      await Promise.all([
        loadCollegeDetails(state.collegeId),
        loadHistoricalChart(state.collegeId, state.currentRange)
      ]);
    } catch (err) {
      console.error(err);
      campusSubtitle.textContent = 'Error loading dashboard data.';
    }
  }

  init();
})();
