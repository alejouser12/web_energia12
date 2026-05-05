let charts = {};
let timeoutActualizacion;
let chartMonitoreo = null;
let modoActual = 'dia';

$(document).ready(function () {
    // Inicializar fechas para el gráfico de líneas
    const hoy = new Date();
    const hoyStr = hoy.toISOString().split('T')[0];
    document.getElementById('fecha-dia').value = hoyStr;
    const hace30Dias = new Date(); hace30Dias.setDate(hoy.getDate() - 30);
    document.getElementById('todos-fecha-ini').value = hace30Dias.toISOString().split('T')[0];
    document.getElementById('todos-fecha-fin').value = hoyStr;

    // Cargar contadores guardados en localStorage
    const contadoresGuardados = localStorage.getItem('contadoresSeleccionados');
    if (contadoresGuardados) {
        const contadoresArray = JSON.parse(contadoresGuardados);
        $('.contador-checkbox').each(function () { if (contadoresArray.includes($(this).val())) $(this).prop('checked', true); });
        $('.contador-linea-checkbox').each(function () { if (contadoresArray.includes($(this).val())) $(this).prop('checked', true); });
    } else {
        $('.contador-checkbox').slice(0, 5).prop('checked', true);
        $('.contador-linea-checkbox').slice(0, 3).prop('checked', true);
    }
    actualizarTextoContadores();

    // Eventos
    $('#fecha-inicio, #fecha-fin').on('change', cargarDatos);
    $('#buscar-contador').on('keyup', filtrarContadores);
    $(document).on('change', '.contador-checkbox', function () { guardarContadoresSeleccionados(); cargarDatos(); });
    $(document).on('change', '.contador-linea-checkbox', function () { guardarContadoresSeleccionados(); cargarLineChart(); });

    // Modo del gráfico de líneas
    document.querySelectorAll('.modo-btn').forEach(btn => {
        btn.addEventListener('click', function () {
            document.querySelectorAll('.modo-btn').forEach(b => b.classList.remove('active'));
            this.classList.add('active');
            modoActual = this.getAttribute('data-modo');
            document.getElementById('controles-dia').style.display = modoActual === 'dia' ? 'block' : 'none';
            document.getElementById('controles-todos').style.display = modoActual === 'todos' ? 'block' : 'none';
            cargarLineChart();
        });
    });
    $('#fecha-dia, #todos-fecha-ini, #todos-fecha-fin').on('change', cargarLineChart);

    cargarDatos();
    cargarLineChart();
});

function guardarContadoresSeleccionados() {
    const contadores = $('.contador-checkbox:checked').map(function () { return $(this).val(); }).get();
    localStorage.setItem('contadoresSeleccionados', JSON.stringify(contadores));
}

function filtrarContadores() {
    const busqueda = $('#buscar-contador').val().toLowerCase();
    $('#lista-contadores .checkbox-item').each(function () {
        $(this).toggle($(this).find('span').text().toLowerCase().includes(busqueda));
    });
}

function seleccionarTodos() {
    $('#lista-contadores .checkbox-item:visible').find('.contador-checkbox').prop('checked', true);
    guardarContadoresSeleccionados();
    cargarDatos();
    Swal.fire({ icon: 'success', title: 'Contadores seleccionados', toast: true, position: 'top-end', showConfirmButton: false, timer: 2000 });
}

function limpiarTodos() {
    $('#lista-contadores .checkbox-item:visible').find('.contador-checkbox').prop('checked', false);
    guardarContadoresSeleccionados();
    cargarDatos();
    Swal.fire({ icon: 'info', title: 'Contadores limpiados', toast: true, position: 'top-end', showConfirmButton: false, timer: 2000 });
}

// ---- Gráficos generales (barras, top, pastel) ----
function cargarDatos() {
    if (timeoutActualizacion) clearTimeout(timeoutActualizacion);
    timeoutActualizacion = setTimeout(() => {
        const contadores = $('.contador-checkbox:checked').map(function () { return $(this).val(); }).get();
        if (contadores.length === 0) { Swal.fire({ icon: 'warning', title: 'Sin contadores', text: 'Seleccione al menos un contador' }); return; }
        $('#loading').addClass('active');
        $.ajax({
            url: '/api/datos',
            method: 'GET',
            data: {
                fecha_ini: $('#fecha-inicio').val(),
                fecha_fin: $('#fecha-fin').val(),
                contadores: contadores
            },
            success: function (res) {
                if (res.error) Swal.fire('Error', res.error, 'error');
                else { actualizarGraficosGenerales(res); actualizarStats(res); }
            },
            error: function () { Swal.fire('Error', 'Error al cargar datos', 'error'); },
            complete: function () { $('#loading').removeClass('active'); }
        });
    }, 500);
}

function actualizarGraficosGenerales(data) {
    // Consumo por hora (barras)
    if (charts.hora) charts.hora.destroy();
    const horas = [...Array(24).keys()];
    const valores = horas.map(h => data.consumo_hora[h] || 0);
    let ultimaHora = 23;
    for (let h = 23; h >= 0; h--) if (valores[h] > 0) { ultimaHora = h; break; }
    charts.hora = new Chart(document.getElementById('chart-hora'), {
        type: 'bar',
        data: { labels: horas.slice(0, ultimaHora + 1).map(h => `${h}:00`), datasets: [{ label: 'Consumo (kWh)', data: valores.slice(0, ultimaHora + 1), backgroundColor: '#3b82f6', borderRadius: 6 }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'top' } } }
    });
    // Top consumidores
    if (charts.top) charts.top.destroy();
    const topEntries = Object.entries(data.top_consumidores).slice(0, 10);
    charts.top = new Chart(document.getElementById('chart-top'), {
        type: 'bar',
        data: { labels: topEntries.map(e => e[0].substring(0, 20)), datasets: [{ label: 'Total kWh', data: topEntries.map(e => e[1]), backgroundColor: '#10b981', borderRadius: 6 }] },
        options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, plugins: { legend: { position: 'top' } } }
    });
    // Pastel
    if (charts.pie) charts.pie.destroy();
    const pieData = Object.entries(data.top_consumidores).slice(0, 8);
    const coloresPie = ['#3b82f6', '#ef4444', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#06b6d4', '#84cc16'];
    charts.pie = new Chart(document.getElementById('chart-pie'), {
        type: 'pie',
        data: { labels: pieData.map(e => e[0].substring(0, 20)), datasets: [{ data: pieData.map(e => e[1]), backgroundColor: coloresPie }] },
        options: { responsive: true, maintainAspectRatio: false, plugins: { tooltip: { callbacks: { label: (ctx) => { const total = ctx.dataset.data.reduce((a, b) => a + b, 0); const pct = ((ctx.raw / total) * 100).toFixed(1); return `${ctx.label}: ${ctx.raw.toFixed(0)} kWh (${pct}%)`; } } }, legend: { position: 'right', labels: { boxWidth: 10, font: { size: 9 } } } } }
    });
}

function actualizarStats(data) {
    const total = data.total_general;
    const maximo = Math.max(...Object.values(data.consumo_hora));
    $('#stats-registros').text(data.total_registros);
    $('#stats-total').text(`${Math.round(total)} kWh`);
    $('#stats-max').text(`${Math.round(maximo)} kWh`);
    $('#stats-contadores').text(data.total_contadores);
}

// ---- Gráfico de líneas (nuevo) ----
function toggleSelectAllLineas() {
    const selectAll = document.getElementById('select-all-lineas');
    document.querySelectorAll('.contador-linea-checkbox').forEach(cb => cb.checked = selectAll.checked);
    actualizarTextoContadores();
    cargarLineChart();
}

function toggleLineaCounter(contador) {
    const cb = document.querySelector(`.contador-linea-checkbox[value="${contador}"]`);
    if (cb) cb.checked = !cb.checked;
    actualizarTextoContadores();
    cargarLineChart();
}

function actualizarTextoContadores() {
    const seleccionados = Array.from(document.querySelectorAll('.contador-linea-checkbox:checked')).map(cb => cb.value);
    const span = document.getElementById('selected-counters-text');
    if (seleccionados.length === 0) span.innerText = 'Seleccionar contadores';
    else if (seleccionados.length <= 3) span.innerText = seleccionados.join(', ');
    else span.innerText = `${seleccionados.length} contadores seleccionados`;
}

function cargarLineChart() {
    const contadores = Array.from(document.querySelectorAll('.contador-linea-checkbox:checked')).map(cb => cb.value);
    if (contadores.length === 0) return;

    let url = `/api/linechart?modo=${modoActual}&contadores[]=${contadores.join('&contadores[]=')}`;
    if (modoActual === 'dia') {
        const fecha = document.getElementById('fecha-dia').value;
        if (!fecha) return;
        url += `&fecha=${fecha}`;
    } else {
        const ini = document.getElementById('todos-fecha-ini').value;
        const fin = document.getElementById('todos-fecha-fin').value;
        if (ini) url += `&fecha_ini=${ini}`;
        if (fin) url += `&fecha_fin=${fin}`;
    }

    $('#loading').addClass('active');
    $.ajax({
        url: url,
        method: 'GET',
        success: function (res) {
            if (res.error) { Swal.fire('Error', res.error, 'error'); return; }
            if (!res.labels || res.labels.length === 0) { Swal.fire('Sin datos', 'No hay registros', 'warning'); return; }
            if (chartMonitoreo) chartMonitoreo.destroy();
            const ctx = document.getElementById('chart-line-monitoreo').getContext('2d');
            const datasets = res.datasets.map(ds => ({
                label: ds.label,
                data: ds.data,
                borderColor: getColorForCounter(ds.label),
                backgroundColor: 'transparent',
                tension: 0.3,
                fill: false,
                pointRadius: 5,
                pointHoverRadius: 8,
                pointBorderColor: getColorForCounter(ds.label),
                pointBackgroundColor: 'white',
                pointBorderWidth: 2
            }));
            chartMonitoreo = new Chart(ctx, {
                type: 'line',
                data: { labels: res.labels, datasets: datasets },
                options: {
                    responsive: true, maintainAspectRatio: false,
                    plugins: { tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${ctx.raw.toFixed(2)} kWh` } }, legend: { position: 'top' } },
                    scales: { y: { beginAtZero: true, title: { display: true, text: 'Consumo (kWh)' } }, x: { title: { display: true, text: modoActual === 'dia' ? 'Hora' : 'Fecha' }, ticks: { maxRotation: 45, minRotation: 45 } } }
                }
            });
        },
        error: function (xhr) { Swal.fire('Error', xhr.responseJSON?.error || 'Error al cargar datos', 'error'); },
        complete: function () { $('#loading').removeClass('active'); }
    });
}

function getColorForCounter(counter) {
    const colors = ['#3b82f6', '#ef4444', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#06b6d4', '#84cc16', '#6366f1', '#f97316'];
    let hash = 0;
    for (let i = 0; i < counter.length; i++) hash = ((hash << 5) - hash) + counter.charCodeAt(i);
    return colors[Math.abs(hash) % colors.length];
}