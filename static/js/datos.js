let timeoutActualizacion;
let datosTabla = [];
let paginaActual = 1;
let filasPorPagina = 15;

$(document).ready(function () {
    const hoy = new Date();
    const ayer = new Date();
    ayer.setDate(ayer.getDate() - 1);

    $('#fecha-inicio').val(ayer.toISOString().split('T')[0]);
    $('#fecha-fin').val(hoy.toISOString().split('T')[0]);

    const contadoresGuardados = localStorage.getItem('contadoresSeleccionados');
    if (contadoresGuardados) {
        const contadoresArray = JSON.parse(contadoresGuardados);
        $('.contador-checkbox').each(function () {
            if (contadoresArray.includes($(this).val())) {
                $(this).prop('checked', true);
            }
        });
    } else {
        $('.contador-checkbox').slice(0, 5).prop('checked', true);
    }

    $('#fecha-inicio, #fecha-fin').on('change', cargarDatos);
    $('#buscar-contador').on('keyup', filtrarContadores);
    $('#filtro-tabla').on('keyup', renderizarTarjetas);
    $('#filtro-contador-tabla').on('change', renderizarTarjetas);
    $(document).on('change', '.contador-checkbox', function () {
        guardarContadoresSeleccionados();
        cargarDatos();
    });

    cargarDatos();
});

function guardarContadoresSeleccionados() {
    const contadores = $('.contador-checkbox:checked').map(function () { return $(this).val(); }).get();
    localStorage.setItem('contadoresSeleccionados', JSON.stringify(contadores));
}

function filtrarContadores() {
    const busqueda = $('#buscar-contador').val().toLowerCase();
    $('#lista-contadores label').each(function () {
        const texto = $(this).find('span').text().toLowerCase();
        $(this).toggle(texto.includes(busqueda));
    });
}

function seleccionarTodos() {
    $('#lista-contadores .checkbox-item:visible').find('.contador-checkbox').prop('checked', true);
    guardarContadoresSeleccionados();
    cargarDatos();
    Swal.fire({ icon: 'success', title: 'Contadores seleccionados', text: 'Todos los contadores visibles han sido seleccionados', toast: true, position: 'top-end', showConfirmButton: false, timer: 2000 });
}

function limpiarTodos() {
    $('#lista-contadores .checkbox-item:visible').find('.contador-checkbox').prop('checked', false);
    guardarContadoresSeleccionados();
    cargarDatos();
    Swal.fire({ icon: 'info', title: 'Contadores limpiados', text: 'Se han deseleccionado todos los contadores', toast: true, position: 'top-end', showConfirmButton: false, timer: 2000 });
}

function setRango(dias) {
    const hoy = new Date();
    const fecha = new Date();
    if (dias === 0) {
        $('#fecha-inicio').val(hoy.toISOString().split('T')[0]);
        $('#fecha-fin').val(hoy.toISOString().split('T')[0]);
    } else if (dias === 1) {
        fecha.setDate(fecha.getDate() - 1);
        $('#fecha-inicio').val(fecha.toISOString().split('T')[0]);
        $('#fecha-fin').val(fecha.toISOString().split('T')[0]);
    } else {
        fecha.setDate(fecha.getDate() - dias);
        $('#fecha-inicio').val(fecha.toISOString().split('T')[0]);
        $('#fecha-fin').val(hoy.toISOString().split('T')[0]);
    }
    cargarDatos();
}

function cargarDatos() {
    if (timeoutActualizacion) clearTimeout(timeoutActualizacion);
    timeoutActualizacion = setTimeout(() => {
        const contadores = $('.contador-checkbox:checked').map(function () { return $(this).val(); }).get();

        if (contadores.length === 0) {
            Swal.fire({ icon: 'warning', title: 'Sin contadores', text: 'Seleccione al menos un contador para ver los datos', confirmButtonColor: '#3b82f6' });
            return;
        }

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
                if (res.error) {
                    Swal.fire({ icon: 'error', title: 'Error', text: res.error, confirmButtonColor: '#ef4444' });
                } else {
                    datosTabla = res.tabla;
                    actualizarFiltroContador(res.top_consumidores);
                    renderizarTarjetas();
                }
            },
            error: function (xhr) {
                const msg = xhr.responseJSON?.error || 'Error al cargar los datos';
                Swal.fire({ icon: 'error', title: 'Error de conexion', text: msg, confirmButtonColor: '#ef4444' });
            },
            complete: function () {
                $('#loading').removeClass('active');
            }
        });
    }, 500);
}

function actualizarFiltroContador(topConsumidores) {
    const select = $('#filtro-contador-tabla');
    const currentVal = select.val();
    select.empty();
    select.append('<option value="">Todos los contadores</option>');
    if (topConsumidores) {
        Object.keys(topConsumidores).forEach(contador => {
            select.append(`<option value="${contador}">${contador}</option>`);
        });
    }
    if (currentVal) select.val(currentVal);
}

function renderizarTarjetas() {
    if (!datosTabla || datosTabla.length === 0) {
        $('#card-container').html('<div class="text-center text-muted py-8">No hay datos disponibles. Seleccione contadores y fechas.</div>');
        $('#pagination').empty();
        $('#info-paginacion').empty();
        return;
    }

    const filtroContador = $('#filtro-contador-tabla').val();
    const filtroTexto = $('#filtro-tabla').val().toLowerCase();

    let datosFiltrados = [...datosTabla];

    if (filtroContador && filtroContador !== '') {
        datosFiltrados = datosFiltrados.filter(row => row[filtroContador] > 0);
    }

    if (filtroTexto) {
        datosFiltrados = datosFiltrados.filter(row => {
            return Object.keys(row).some(key =>
                String(row[key]).toLowerCase().includes(filtroTexto)
            );
        });
    }

    const totalFilas = datosFiltrados.length;
    const totalPaginas = Math.ceil(totalFilas / filasPorPagina);
    if (paginaActual > totalPaginas) paginaActual = 1;

    const inicio = (paginaActual - 1) * filasPorPagina;
    const fin = inicio + filasPorPagina;
    const datosPagina = datosFiltrados.slice(inicio, fin);

    // Obtener contadores (excluyendo fecha, hora, consumo_total)
    let contadores = Object.keys(datosTabla[0]).filter(key => key !== 'fecha' && key !== 'hora' && key !== 'consumo_total');

    // Encontrar el valor maximo para las barras
    let maxValor = 0;
    datosPagina.forEach(row => {
        contadores.forEach(c => {
            if (row[c] > maxValor) maxValor = row[c];
        });
    });
    maxValor = maxValor || 1;

    let html = '';
    datosPagina.forEach((row, idx) => {
        const horaMostrar = row.hora || '00:00';

        // Filtrar contadores que tienen valor > 0 para esta tarjeta
        let contadoresConValor = contadores.filter(c => row[c] > 0);

        // Si no hay contadores con valor, mostrar un mensaje
        if (contadoresConValor.length === 0) {
            html += `
                <div class="data-card" onclick="mostrarDetalle(${inicio + idx})">
                    <div class="flex justify-between items-start mb-3">
                        <div class="flex items-center gap-3 flex-wrap">
                            <span class="badge badge-fecha">Fecha: ${row.fecha}</span>
                            <span class="badge badge-hora">Hora: ${horaMostrar}</span>
                            <span class="total-badge">Total: 0.00 kWh</span>
                        </div>
                        <span class="text-xs text-muted">#${inicio + idx + 1}</span>
                    </div>
                    <div class="text-center text-muted py-4">
                        No hay consumo registrado en esta hora
                    </div>
                </div>
            `;
        } else {
            html += `
                <div class="data-card" onclick="mostrarDetalle(${inicio + idx})">
                    <div class="flex justify-between items-start mb-3">
                        <div class="flex items-center gap-3 flex-wrap">
                            <span class="badge badge-fecha">Fecha: ${row.fecha}</span>
                            <span class="badge badge-hora">Hora: ${horaMostrar}</span>
                            <span class="total-badge">Total: ${row.consumo_total.toFixed(2)} kWh</span>
                        </div>
                        <span class="text-xs text-muted">#${inicio + idx + 1}</span>
                    </div>
                    <div class="grid grid-cols-1 gap-2">
            `;

            contadoresConValor.forEach(contador => {
                const valor = row[contador];
                const porcentaje = (valor / maxValor) * 100;
                html += `
                    <div>
                        <div class="flex justify-between text-xs mb-1">
                            <span class="text-secondary">${contador}</span>
                            <span class="font-semibold text-primary">${valor.toFixed(2)} kWh</span>
                        </div>
                        <div class="value-bar">
                            <div class="value-fill" style="width: ${porcentaje}%"></div>
                        </div>
                    </div>
                `;
            });

            html += `
                    </div>
                </div>
            `;
        }
    });

    $('#card-container').html(html);

    let paginationHtml = '';
    paginationHtml += `<button onclick="cambiarPagina(1)" ${paginaActual === 1 ? 'disabled' : ''}>Primera</button>`;
    paginationHtml += `<button onclick="cambiarPagina(${paginaActual - 1})" ${paginaActual === 1 ? 'disabled' : ''}>Anterior</button>`;

    for (let i = Math.max(1, paginaActual - 2); i <= Math.min(totalPaginas, paginaActual + 2); i++) {
        paginationHtml += `<button onclick="cambiarPagina(${i})" class="${i === paginaActual ? 'active' : ''}">${i}</button>`;
    }

    paginationHtml += `<button onclick="cambiarPagina(${paginaActual + 1})" ${paginaActual === totalPaginas ? 'disabled' : ''}>Siguiente</button>`;
    paginationHtml += `<button onclick="cambiarPagina(${totalPaginas})" ${paginaActual === totalPaginas ? 'disabled' : ''}>Ultima</button>`;

    $('#pagination').html(paginationHtml);
    $('#info-paginacion').text(`Mostrando ${inicio + 1} - ${Math.min(fin, totalFilas)} de ${totalFilas} registros`);
}

function mostrarDetalle(indiceGlobal) {
    const filtroContador = $('#filtro-contador-tabla').val();
    const filtroTexto = $('#filtro-tabla').val().toLowerCase();

    let datosFiltrados = [...datosTabla];

    if (filtroContador && filtroContador !== '') {
        datosFiltrados = datosFiltrados.filter(row => row[filtroContador] > 0);
    }

    if (filtroTexto) {
        datosFiltrados = datosFiltrados.filter(row => {
            return Object.keys(row).some(key =>
                String(row[key]).toLowerCase().includes(filtroTexto)
            );
        });
    }

    const row = datosFiltrados[indiceGlobal];
    if (!row) return;

    const contadores = Object.keys(row).filter(key => key !== 'fecha' && key !== 'hora' && key !== 'consumo_total');
    const horaMostrar = row.hora || '00:00';

    // Filtrar solo contadores con valor > 0 para el detalle
    let contadoresConValor = contadores.filter(c => row[c] > 0);

    let detalles = '<div style="max-height: 400px; overflow-y: auto;">';
    detalles += `<p class="font-bold text-lg mb-2">Fecha: ${row.fecha} | Hora: ${horaMostrar}</p>`;
    detalles += `<p class="font-semibold text-blue-600 mb-3">Consumo Total: ${(row.consumo_total || 0).toFixed(2)} kWh</p>`;
    detalles += '<div class="border-t my-2"></div>';

    if (contadoresConValor.length === 0) {
        detalles += '<p class="text-center text-muted py-4">No hay consumo registrado en esta hora</p>';
    } else {
        contadoresConValor.forEach(c => {
            detalles += `<div class="flex justify-between py-1"><span class="font-medium">${c}:</span><span class="font-bold text-blue-600">${(row[c] || 0).toFixed(2)} kWh</span></div>`;
        });
    }

    detalles += '</div>';

    Swal.fire({
        title: 'Detalle de Consumo',
        html: detalles,
        icon: 'info',
        confirmButtonColor: '#3b82f6',
        background: document.body.classList.contains('dark') ? '#1e293b' : '#ffffff',
        color: document.body.classList.contains('dark') ? '#f1f5f9' : '#1e293b'
    });
}

function cambiarPagina(pagina) {
    const filtroContador = $('#filtro-contador-tabla').val();
    const filtroTexto = $('#filtro-tabla').val().toLowerCase();

    let datosFiltrados = [...datosTabla];

    if (filtroContador && filtroContador !== '') {
        datosFiltrados = datosFiltrados.filter(row => row[filtroContador] > 0);
    }

    if (filtroTexto) {
        datosFiltrados = datosFiltrados.filter(row => {
            return Object.keys(row).some(key =>
                String(row[key]).toLowerCase().includes(filtroTexto)
            );
        });
    }

    const totalPaginas = Math.ceil(datosFiltrados.length / filasPorPagina);
    if (pagina >= 1 && pagina <= totalPaginas) {
        paginaActual = pagina;
        renderizarTarjetas();
    }
}