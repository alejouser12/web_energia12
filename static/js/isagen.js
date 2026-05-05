let chart = null;
let ultimoRango = { inicio: null, fin: null };

$(document).ready(async function () {
    // Asegurar que los checkboxes estén marcados por defecto
    if (!$('#chk-33000').is(':checked')) $('#chk-33000').prop('checked', true);
    if (!$('#chk-13200').is(':checked')) $('#chk-13200').prop('checked', true);

    // Cargar la última fecha disponible para inicializar
    const ultimaFecha = await obtenerUltimaFecha();

    if (ultimaFecha) {
        $('#fecha-simple').val(ultimaFecha);
        $('#fecha-inicio').val(ultimaFecha);
        $('#fecha-fin').val(ultimaFecha);
        ultimoRango.inicio = ultimaFecha;
        ultimoRango.fin = ultimaFecha;
    }

    // Toggle día/rango
    $('#toggle-rango').change(function () {
        if ($(this).is(':checked')) {
            $('#fecha-simple-group').hide();
            $('#fecha-rango-group').addClass('show');
        } else {
            $('#fecha-simple-group').show();
            $('#fecha-rango-group').removeClass('show');
        }
        $('#btn-back-to-rango').hide();
        cargarDatos();
    });

    $('#btn-actualizar').click(cargarDatos);
    $('#chk-33000, #chk-13200').change(cargarDatos);

    $('#btn-back-to-rango').click(function () {
        if (ultimoRango.inicio && ultimoRango.fin) {
            $('#fecha-inicio').val(ultimoRango.inicio);
            $('#fecha-fin').val(ultimoRango.fin);
        }
        $('#toggle-rango').prop('checked', true).trigger('change');
    });

    // Cargar datos automáticamente al iniciar, sin mostrar alertas
    cargarDatos(true);
});

function obtenerUltimaFecha() {
    return new Promise((resolve) => {
        $.ajax({
            url: '/api/isagen',
            method: 'GET',
            data: { transformadores: ['33000', '13200'] },
            success: function (res) {
                if (res && res.tabla && res.tabla.length > 0) {
                    if (res.modo === 'dia') {
                        resolve(res.fecha);
                    } else {
                        // rango: tomar la última fecha de la tabla
                        const ultimaFila = res.tabla[res.tabla.length - 1];
                        resolve(ultimaFila.Fecha);
                    }
                } else {
                    resolve(null);
                }
            },
            error: function () { resolve(null); }
        });
    });
}

function cargarDatos(silenciar = false) {
    const usarRango = $('#toggle-rango').is(':checked');
    let fechaIni, fechaFin;

    if (usarRango) {
        fechaIni = $('#fecha-inicio').val();
        fechaFin = $('#fecha-fin').val();
        if (!fechaIni || !fechaFin) {
            if (!silenciar) Swal.fire('Error', 'Seleccione ambas fechas', 'error');
            return;
        }
        ultimoRango.inicio = fechaIni;
        ultimoRango.fin = fechaFin;
        $('#btn-back-to-rango').hide();
    } else {
        fechaIni = $('#fecha-simple').val();
        fechaFin = $('#fecha-simple').val();
        if (!fechaIni) {
            if (!silenciar) Swal.fire('Error', 'Seleccione una fecha', 'error');
            return;
        }
        // Mostrar botón de retroceso solo si hay un rango previo guardado
        if (ultimoRango.inicio && ultimoRango.fin) {
            $('#btn-back-to-rango').show();
        } else {
            $('#btn-back-to-rango').hide();
        }
    }

    const transformadores = [];
    if ($('#chk-33000').is(':checked')) transformadores.push('33000');
    if ($('#chk-13200').is(':checked')) transformadores.push('13200');

    if (transformadores.length === 0) {
        if (!silenciar) Swal.fire('Error', 'Seleccione al menos un transformador', 'error');
        return;
    }

    $('#loading').addClass('active');

    $.ajax({
        url: '/api/isagen',
        method: 'GET',
        data: {
            fecha_ini: fechaIni,
            fecha_fin: fechaFin,
            transformadores: transformadores
        },
        success: function (res) {
            if (res.error) {
                $('#tabla-body').html(`<tr><td colspan="3" class="text-center">${res.error}</td></tr>`);
                if (chart) chart.destroy();
                return;
            }
            if (!res.tabla || res.tabla.length === 0) {
                $('#tabla-body').html('<tr><td colspan="3" class="text-center">No hay datos en el rango seleccionado</td></tr>');
                if (chart) chart.destroy();
                return;
            }
            actualizarGrafico(res);
            actualizarTabla(res);
        },
        error: function (xhr) {
            const msg = xhr.responseJSON?.error || 'Error al cargar datos';
            $('#tabla-body').html(`<tr><td colspan="3" class="text-center">${msg}</td></tr>`);
            if (chart) chart.destroy();
        },
        complete: function () {
            $('#loading').removeClass('active');
        }
    });
}

function actualizarGrafico(data) {
    if (chart) chart.destroy();

    const ctx = document.getElementById('chart-isagen').getContext('2d');
    chart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: data.labels,
            datasets: data.datasets.map(ds => ({
                label: ds.label,
                data: ds.data,
                borderColor: ds.borderColor,
                backgroundColor: 'transparent',
                tension: 0.3,
                fill: false,
                pointRadius: 5,
                pointHoverRadius: 8,
                pointBorderColor: ds.borderColor,
                pointBackgroundColor: 'white',
                pointBorderWidth: 2
            }))
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                tooltip: { callbacks: { label: (ctx) => `${ctx.dataset.label}: ${ctx.raw.toFixed(2)} ${data.unidades}` } },
                legend: { position: 'top' }
            },
            scales: {
                y: { beginAtZero: true, title: { display: true, text: `Consumo (${data.unidades})` } },
                x: { title: { display: true, text: data.modo === 'dia' ? 'Hora' : 'Fecha' }, ticks: { maxRotation: 45, minRotation: 45 } }
            }
        }
    });
}

function actualizarTabla(data) {
    const tabla = data.tabla;
    const modo = data.modo;
    let html = '';

    if (!tabla || tabla.length === 0) {
        $('#tabla-body').html('<tr><td colspan="3" class="text-center">No hay datos</td></tr>');
        return;
    }

    const esModoRango = (modo === 'rango');

    for (let i = 0; i < tabla.length; i++) {
        const row = tabla[i];
        const primerCampo = row.Hora !== undefined ? row.Hora : row.Fecha;
        const onclickAttr = esModoRango ? `onclick="verDetalleDia('${primerCampo}')"` : '';
        const claseFila = esModoRango ? 'fila-clic' : 'sin-clic';
        html += `<tr class="${claseFila}" ${onclickAttr}>`;
        html += `<td class="font-medium">${primerCampo}</td>`;
        html += `<td>${(row['33000V'] || 0).toFixed(2)}</td>`;
        html += `<td>${(row['13200V'] || 0).toFixed(2)}</td>`;
        html += '</tr>';
    }

    $('#tabla-body').html(html);
}

window.verDetalleDia = function (fecha) {
    // Cambiar a modo día con la fecha seleccionada
    $('#toggle-rango').prop('checked', false).trigger('change');
    $('#fecha-simple').val(fecha);
    cargarDatos();
};