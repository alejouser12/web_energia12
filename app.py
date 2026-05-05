from flask import Flask, render_template, jsonify, request, session, redirect, url_for
from flask_cors import CORS
import pyodbc
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import math
import json
import os
from scipy import stats

app = Flask(__name__)
app.secret_key = 'clave_super_segura_para_sesiones_2024'
CORS(app)

# ===================== CONFIGURACIÓN BD =====================
DB_CONFIG = {
    'driver': '{ODBC Driver 17 for SQL Server}',
    'server': 'TSRVSCADA',
    'database': 'Energia_Planta',
    'username': 'pulse',
    'password': 'Puls3.sc4d4$Toptec',
    'table': 'Consumo_KWH_General'
}

CONTADORES = [
    'formacion_2', 'seccion_refinacion', 'barraje_enlace_transformadores',
    'medidor_pulper', 'refinador_1_350', 'refinador_2_600',
    'totalizador_master_pack', 'transformador_principal_trf1',
    'transformador_principal_trf2', 'formacion_1',
    'totalizador_salida_1000', 'salida_carga_500', 'onduladora_1',
    'onduladora_2', 'medida_460_voltios_350', 'medidor_rotomoldeo',
    'preparacion_1', 'tablero_servicios_generales', 'Medidor_Compresor',
    'Energia_Subestacion_Acople'
]

# Archivo para persistir metas individuales
METAS_FILE = 'metas.json'

def cargar_metas():
    if os.path.exists(METAS_FILE):
        with open(METAS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"individuales": {"Medidor_Compresor": 100000.0}}

def guardar_metas(metas):
    with open(METAS_FILE, 'w', encoding='utf-8') as f:
        json.dump(metas, f, indent=2, ensure_ascii=False)

METAS = cargar_metas()
META_CONTADORES = METAS["individuales"]

# ===================== FUNCIONES AUXILIARES =====================
def limpiar_valor(obj):
    if isinstance(obj, (np.float64, np.float32, float)):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, (np.int64, np.int32, np.int16, np.int8)):
        return int(obj)
    if isinstance(obj, (np.bool_)):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return [limpiar_valor(x) for x in obj]
    if isinstance(obj, dict):
        return {k: limpiar_valor(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [limpiar_valor(v) for v in obj]
    if isinstance(obj, pd.Timestamp):
        return obj.strftime('%Y-%m-%d')
    return obj

def convertir_a_nativo(obj):
    return limpiar_valor(obj)

def get_db_connection():
    try:
        conn_str = (f"DRIVER={DB_CONFIG['driver']};"
                   f"SERVER={DB_CONFIG['server']};"
                   f"DATABASE={DB_CONFIG['database']};"
                   f"UID={DB_CONFIG['username']};"
                   f"PWD={DB_CONFIG['password']};"
                   f"TrustServerCertificate=yes;")
        return pyodbc.connect(conn_str, timeout=30)
    except Exception as e:
        print(f"Error de conexion: {e}")
        return None

def calcular_probabilidad(meta, total_ytd, proyeccion):
    if total_ytd >= meta:
        return 100.0
    if proyeccion <= meta:
        return 100.0
    return round((meta / proyeccion) * 100, 2)

# ===================== AUTENTICACIÓN =====================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username == 'jjvelasquez' and password == 'Toptec2026':
            session['user'] = username
            return redirect(url_for('index'))
        return render_template('login.html', error='Credenciales incorrectas')
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('index'))

# ===================== RUTAS PRINCIPALES =====================
@app.route('/')
def index():
    return render_template('index.html', contadores=CONTADORES, usuario=session.get('user'))

@app.route('/datos')
def datos():
    return render_template('datos.html', contadores=CONTADORES, usuario=session.get('user'))

@app.route('/isagen')
def isagen():
    return render_template('isagen.html', usuario=session.get('user'))

@app.route('/monitoreo')
def monitoreo():
    return render_template('monitoreo.html', contadores=CONTADORES, usuario=session.get('user'))

@app.route('/predicciones')
def predicciones():
    contador_default = 'Medidor_Compresor'
    meta_val = META_CONTADORES.get(contador_default, 0.0)
    meta = {'contador': contador_default, 'meta': meta_val, 'unidad': 'kWh'}
    return render_template('predicciones.html', 
                         contadores=CONTADORES, 
                         usuario=session.get('user'), 
                         meta=meta, 
                         metas_individuales=META_CONTADORES)

@app.route('/meta-consumo')
def meta_consumo_redirect():
    return redirect(url_for('predicciones'))

@app.route('/config-metas')
def config_metas():
    if 'user' not in session or session.get('user') != 'jjvelasquez':
        return redirect(url_for('login'))
    return render_template('config_metas.html', 
                         contadores=CONTADORES, 
                         usuario=session.get('user'), 
                         metas_individuales=META_CONTADORES)

@app.route('/alertas')
def alertas():
    return render_template('alertas.html', 
                         contadores=CONTADORES, 
                         usuario=session.get('user'), 
                         thresholds={})

@app.route('/estadisticas')
def estadisticas():
    return render_template('estadisticas.html', contadores=CONTADORES, usuario=session.get('user'))

# ===================== NUEVA RUTA PARA COMPARATIVAS =====================
@app.route('/comparativas')
def comparativas():
    return render_template('comparativas.html', usuario=session.get('user'))

# ===================== APIS =====================
@app.route('/api/contadores')
def get_contadores():
    return jsonify(CONTADORES)

# API para gráficos principales (barras, top, pastel)
@app.route('/api/datos')
def get_datos():
    try:
        fecha_ini = request.args.get('fecha_ini')
        fecha_fin = request.args.get('fecha_fin')
        contadores = request.args.getlist('contadores[]')
        
        if not contadores:
            return jsonify({'error': 'Seleccione al menos un contador'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexion'}), 500
        
        cursor = conn.cursor()
        cursor.execute(f"SELECT TOP 1 * FROM {DB_CONFIG['table']}")
        columnas = [col[0] for col in cursor.description]
        tiene_hora = 'hora' in columnas
        cursor.close()
        
        contadores_existentes = [c for c in contadores if c in columnas]
        if not contadores_existentes:
            conn.close()
            return jsonify({'error': 'Ningún contador existe'}), 400
        
        if tiene_hora:
            query = f"""
                SELECT Fecha, hora, {', '.join(contadores_existentes)}
                FROM {DB_CONFIG['table']}
                WHERE Fecha >= ? AND Fecha <= ?
                ORDER BY Fecha, hora
            """
            df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
            df['hora_str'] = df['hora'].astype(str)
            df['hora_num'] = df['hora_str'].str.split(':').str[0].astype(int)
        else:
            query = f"""
                SELECT Fecha, {', '.join(contadores_existentes)}
                FROM {DB_CONFIG['table']}
                WHERE Fecha >= ? AND Fecha <= ?
                ORDER BY Fecha
            """
            df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
            df['hora'] = '12:00'
            df['hora_num'] = 12
        
        conn.close()
        if df.empty:
            return jsonify({'error': 'No hay datos'}), 400
        
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        
        consumo_hora = {h: 0 for h in range(24)}
        for _, row in df.iterrows():
            hora = int(row['hora_num'])
            for col in contadores_existentes:
                val = row[col]
                if pd.notna(val):
                    consumo_hora[hora] += float(val)
        
        totals = {}
        for col in contadores_existentes:
            s = df[col].sum()
            totals[col] = float(s) if pd.notna(s) else 0
        totals = dict(sorted(totals.items(), key=lambda x: x[1], reverse=True))
        
        evolucion = []
        for i in range(len(df)):
            fecha_val = df['Fecha'].iloc[i]
            punto = {
                'fecha': fecha_val.strftime('%Y-%m-%d'),
                'hora': str(df['hora'].iloc[i])
            }
            for col in contadores_existentes:
                val = df[col].iloc[i]
                punto[col] = float(val) if pd.notna(val) else 0
            evolucion.append(punto)
        
        total_general = sum(totals.values())
        
        return jsonify({
            'success': True,
            'consumo_hora': convertir_a_nativo(consumo_hora),
            'top_consumidores': convertir_a_nativo(totals),
            'evolucion': convertir_a_nativo(evolucion),
            'total_registros': len(df),
            'total_contadores': len(contadores_existentes),
            'total_general': float(total_general),
            'contadores': contadores_existentes
        })
    except Exception as e:
        print(f"Error /api/datos: {e}")
        return jsonify({'error': str(e)}), 500

# API para monitoreo (gráfico de líneas)
@app.route('/api/monitoreo')
def get_monitoreo_data():
    try:
        modo = request.args.get('modo', 'dia')
        contadores = request.args.getlist('contadores[]')
        if not contadores:
            return jsonify({'error': 'Seleccione al menos un contador'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        
        cursor = conn.cursor()
        cursor.execute(f"SELECT TOP 1 * FROM {DB_CONFIG['table']}")
        columnas = [col[0] for col in cursor.description]
        tiene_hora = 'hora' in columnas
        cursor.close()
        
        contadores_existentes = [c for c in contadores if c in columnas]
        if not contadores_existentes:
            conn.close()
            return jsonify({'error': 'Ningún contador existe'}), 400
        
        if modo == 'dia':
            fecha = request.args.get('fecha')
            if not fecha:
                return jsonify({'error': 'Se requiere fecha'}), 400
            if not tiene_hora:
                return jsonify({'error': 'La tabla no tiene columna hora'}), 400
            
            query = f"""
                SELECT hora, {', '.join(contadores_existentes)}
                FROM {DB_CONFIG['table']}
                WHERE Fecha = ?
                ORDER BY hora
            """
            df = pd.read_sql_query(query, conn, params=(fecha,))
            conn.close()
            if df.empty:
                return jsonify({'error': f'No hay datos para {fecha}'}), 400
            
            df['hora_num'] = df['hora'].astype(str).str.extract(r'(\d+)')[0].astype(int)
            valores_por_hora = {h: {c: 0 for c in contadores_existentes} for h in range(24)}
            for _, row in df.iterrows():
                h = row['hora_num']
                for c in contadores_existentes:
                    val = row[c]
                    if pd.notna(val):
                        valores_por_hora[h][c] += float(val)
            
            ultima_hora = 0
            for h in range(23, -1, -1):
                if any(valores_por_hora[h][c] > 0 for c in contadores_existentes):
                    ultima_hora = h
                    break
            horas = list(range(ultima_hora + 1))
            labels = [f"{h}:00" for h in horas]
            datasets = []
            for c in contadores_existentes:
                datasets.append({
                    'label': c,
                    'data': [valores_por_hora[h][c] for h in horas],
                    'borderColor': '#3b82f6',
                    'backgroundColor': 'transparent'
                })
            return jsonify(convertir_a_nativo({'labels': labels, 'datasets': datasets}))
        
        elif modo == 'todos':
            fecha_ini = request.args.get('fecha_ini')
            fecha_fin = request.args.get('fecha_fin')
            if not fecha_ini or not fecha_fin:
                cursor = conn.cursor()
                cursor.execute(f"SELECT MIN(Fecha) as min_f, MAX(Fecha) as max_f FROM {DB_CONFIG['table']}")
                row = cursor.fetchone()
                fecha_ini = row.min_f.strftime('%Y-%m-%d') if row.min_f else None
                fecha_fin = row.max_f.strftime('%Y-%m-%d') if row.max_f else None
                cursor.close()
                if not fecha_ini:
                    conn.close()
                    return jsonify({'error': 'No hay datos históricos'}), 400
            
            query = f"""
                SELECT Fecha, {', '.join(contadores_existentes)}
                FROM {DB_CONFIG['table']}
                WHERE Fecha >= ? AND Fecha <= ?
                ORDER BY Fecha
            """
            df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
            conn.close()
            if df.empty:
                return jsonify({'error': 'No hay datos en el rango'}), 400
            
            df['Fecha'] = pd.to_datetime(df['Fecha'])
            df_daily = df.groupby(df['Fecha'].dt.date)[contadores_existentes].sum().reset_index()
            df_daily['Fecha'] = pd.to_datetime(df_daily['Fecha'])
            df_daily = df_daily[(df_daily[contadores_existentes] > 0).any(axis=1)]
            if df_daily.empty:
                return jsonify({'error': 'No hay días con consumo positivo'}), 400
            
            labels = df_daily['Fecha'].dt.strftime('%Y-%m-%d').tolist()
            datasets = []
            for c in contadores_existentes:
                datasets.append({
                    'label': c,
                    'data': df_daily[c].tolist(),
                    'borderColor': '#3b82f6',
                    'backgroundColor': 'transparent'
                })
            return jsonify(convertir_a_nativo({'labels': labels, 'datasets': datasets}))
        else:
            return jsonify({'error': 'Modo no válido'}), 400
    except Exception as e:
        print(f"Error /api/monitoreo: {e}")
        return jsonify({'error': str(e)}), 500

# API para metas y predicciones (corregida para permitir meta=0 al eliminar)
@app.route('/api/predicciones', methods=['GET', 'POST'])
def api_predicciones():
    global META_CONTADORES, METAS
    if request.method == 'POST':
        if 'user' not in session:
            return jsonify({'error': 'No autorizado'}), 403
        data = request.get_json(silent=True) or {}
        scope = data.get('scope') or request.form.get('scope')
        # CORRECCIÓN: permite capturar el valor 0 correctamente
        meta_val = data.get('meta') if data.get('meta') is not None else request.form.get('meta')
        contador = data.get('contador') or request.form.get('contador')
        
        if meta_val is None:
            return jsonify({'error': 'Se requiere meta'}), 400
        try:
            meta_val = float(meta_val)
        except ValueError:
            return jsonify({'error': 'Meta inválida'}), 400
        
        if scope == 'individual' and contador:
            if contador not in CONTADORES:
                return jsonify({'error': 'Contador no válido'}), 400
            if meta_val <= 0:
                META_CONTADORES.pop(contador, None)
            else:
                META_CONTADORES[contador] = max(meta_val, 0)
            METAS['individuales'] = META_CONTADORES
            guardar_metas(METAS)
            return jsonify({'success': True})
        else:
            return jsonify({'error': 'Parámetros inválidos'}), 400
    
    # GET
    scope = request.args.get('scope', 'individual')
    if scope == 'all':
        suma_individuales = sum(META_CONTADORES.values())
        meta_planta_dinamica = {'meta': suma_individuales, 'unidad': 'kWh'}
        return jsonify(convertir_a_nativo({
            'success': True,
            'meta_planta': meta_planta_dinamica,
            'metas_individuales': [{'contador': k, 'meta': v} for k, v in META_CONTADORES.items()]
        }))
    
    if scope == 'planta':
        meta_planta = sum(META_CONTADORES.values())
        unidad = 'kWh'
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        fecha_fin = datetime.now().date()
        fecha_ini = datetime(fecha_fin.year, 1, 1).date()
        query = f"""
            SELECT Fecha, {', '.join(CONTADORES)}
            FROM {DB_CONFIG['table']}
            WHERE Fecha >= ? AND Fecha <= ?
            ORDER BY Fecha
        """
        df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
        conn.close()
        if df.empty:
            return jsonify({'error': 'No hay datos suficientes'}), 400
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        df['total'] = df[CONTADORES].sum(axis=1)
        total_ytd = df['total'].sum()
        X = np.arange(len(df)).astype(float)
        y = df['total'].values.astype(float)
        if len(X) > 1:
            slope, intercept, _, _, _ = stats.linregress(X, y)
            hoy = datetime.now().date()
            fin_anio = datetime(hoy.year, 12, 31).date()
            dias_restantes = (fin_anio - hoy).days
            proyeccion_anual = total_ytd + slope * dias_restantes
            proyeccion_anual = max(proyeccion_anual, 0)
        else:
            proyeccion_anual = total_ytd
        avance = (total_ytd / meta_planta * 100) if meta_planta > 0 else 0
        probabilidad = calcular_probabilidad(meta_planta, total_ytd, proyeccion_anual)
        return jsonify(convertir_a_nativo({
            'success': True,
            'scope': 'planta',
            'contador': "Planta",
            'meta': round(meta_planta, 2),
            'unidad': unidad,
            'total_ytd': round(total_ytd, 2),
            'proyeccion_anual': round(proyeccion_anual, 2),
            'avance': round(avance, 2),
            'probabilidad': probabilidad,
            'fechas': df['Fecha'].dt.strftime('%Y-%m-%d').tolist(),
            'valores': [round(v, 2) for v in df['total'].tolist()]
        }))
    
    else:  # individual
        contador = request.args.get('contador', 'Medidor_Compresor')
        if contador not in CONTADORES:
            return jsonify({'error': 'Contador no válido'}), 400
        meta = META_CONTADORES.get(contador, 0.0)
        if meta <= 0:
            return jsonify({'error': f'No hay meta configurada para {contador}'}), 404
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        fecha_fin = datetime.now().date()
        fecha_ini = datetime(fecha_fin.year, 1, 1).date()
        query = f"""
            SELECT Fecha, SUM({contador}) as total
            FROM {DB_CONFIG['table']}
            WHERE Fecha >= ? AND Fecha <= ?
            GROUP BY Fecha
            ORDER BY Fecha
        """
        df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
        conn.close()
        if df.empty:
            return jsonify({'error': 'No hay datos históricos'}), 400
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        total_ytd = df['total'].sum()
        X = np.arange(len(df)).astype(float)
        y = df['total'].values.astype(float)
        if len(X) > 1:
            slope, intercept, _, _, _ = stats.linregress(X, y)
            hoy = datetime.now().date()
            fin_anio = datetime(hoy.year, 12, 31).date()
            dias_restantes = (fin_anio - hoy).days
            proyeccion_anual = total_ytd + slope * dias_restantes
            proyeccion_anual = max(proyeccion_anual, 0)
        else:
            proyeccion_anual = total_ytd
        avance = (total_ytd / meta * 100) if meta > 0 else 0
        probabilidad = calcular_probabilidad(meta, total_ytd, proyeccion_anual)
        return jsonify(convertir_a_nativo({
            'success': True,
            'contador': contador,
            'meta': round(meta, 2),
            'unidad': 'kWh',
            'total_ytd': round(total_ytd, 2),
            'proyeccion_anual': round(proyeccion_anual, 2),
            'avance': round(avance, 2),
            'probabilidad': probabilidad,
            'fechas': df['Fecha'].dt.strftime('%Y-%m-%d').tolist(),
            'valores': [round(v, 2) for v in df['total'].tolist()]
        }))

# API para alertas (simplificada)
@app.route('/api/alertas')
def get_alertas():
    try:
        mode = request.args.get('mode', 'rango')
        if mode == 'dia':
            fecha_ini = request.args.get('fecha') or request.args.get('fecha_ini')
            fecha_fin = fecha_ini
            if not fecha_ini:
                return jsonify({'error': 'Se requiere fecha'}), 400
        else:
            fecha_ini = request.args.get('fecha_ini')
            fecha_fin = request.args.get('fecha_fin')
            if not fecha_ini or not fecha_fin:
                today = datetime.now().date()
                fecha_fin = today.strftime('%Y-%m-%d')
                fecha_ini = datetime(today.year, 1, 1).strftime('%Y-%m-%d')
        contadores = request.args.getlist('contadores[]') or CONTADORES
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        select_cols = ['Fecha'] + [c for c in contadores if c in CONTADORES]
        query = f"SELECT {', '.join(select_cols)} FROM {DB_CONFIG['table']} WHERE Fecha >= ? AND Fecha <= ? ORDER BY Fecha"
        df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
        conn.close()
        if df.empty:
            return jsonify({'error': 'No hay datos'}), 400
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        return jsonify({
            'success': True,
            'contadores': contadores,
            'thresholds': {},
            'alertas': [],
            'alerta_total': 0
        })
    except Exception as e:
        print(f"Error /api/alertas: {e}")
        return jsonify({'error': str(e)}), 500

# API para estadísticas avanzadas (R², regresión)
@app.route('/api/estadisticas')
def get_estadisticas():
    try:
        contador = request.args.get('contador')
        if not contador:
            return jsonify({'error': 'Se requiere contador'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        
        fecha_fin = datetime.now().date()
        fecha_ini = fecha_fin - timedelta(days=90)
        query = f"""
            SELECT Fecha, SUM({contador}) as total
            FROM {DB_CONFIG['table']}
            WHERE Fecha >= ? AND Fecha <= ?
            GROUP BY Fecha
            ORDER BY Fecha
        """
        df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
        conn.close()
        
        if df.empty or df['total'].sum() == 0:
            return jsonify({'error': 'No hay datos suficientes'}), 400
        
        df['Fecha'] = pd.to_datetime(df['Fecha'])
        X = np.arange(len(df))
        y = df['total'].values
        slope, intercept, r_value, _, _ = stats.linregress(X, y)
        r2 = r_value ** 2
        y_pred = slope * X + intercept
        
        return jsonify(convertir_a_nativo({
            'success': True,
            'contador': contador,
            'pendiente': round(slope, 2),
            'intercepto': round(intercept, 2),
            'r_cuadrado': round(r2, 4),
            'fechas': df['Fecha'].dt.strftime('%Y-%m-%d').tolist(),
            'valores_observados': [round(v, 2) for v in y],
            'valores_estimados': [round(v, 2) for v in y_pred]
        }))
    except Exception as e:
        print(f"Error /api/estadisticas: {e}")
        return jsonify({'error': str(e)}), 500

# ===================== API ISAGEN =====================
@app.route('/api/isagen')
def get_isagen_data():
    try:
        fecha_ini = request.args.get('fecha_ini')
        fecha_fin = request.args.get('fecha_fin')
        transformadores = request.args.getlist('transformadores[]')
        
        if not fecha_ini or not fecha_fin:
            conn = get_db_connection()
            if not conn:
                return jsonify({'error': 'Error de conexión'}), 500
            cursor = conn.cursor()
            cursor.execute("SELECT MAX(fecha) as max_fecha FROM CONSUMO_kWh_ISAGEN")
            row = cursor.fetchone()
            cursor.close()
            conn.close()
            if row and row.max_fecha:
                ultima_fecha = row.max_fecha.strftime('%Y-%m-%d')
                fecha_ini = ultima_fecha
                fecha_fin = ultima_fecha
            else:
                return jsonify({'error': 'No hay datos disponibles'}), 400
        
        if not transformadores:
            return jsonify({'error': 'Seleccione al menos un transformador'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        
        cursor = conn.cursor()
        cursor.execute("SELECT TOP 1 * FROM CONSUMO_kWh_ISAGEN")
        columnas = [col[0] for col in cursor.description]
        cursor.close()
        if 'fecha' not in columnas or 'Hora' not in columnas:
            conn.close()
            return jsonify({'error': 'La tabla no tiene las columnas esperadas'}), 400
        
        select_cols = ['fecha', 'Hora']
        if '33000' in transformadores:
            select_cols.append('Activa_transformador_33000V')
        if '13200' in transformadores:
            select_cols.append('Activa_transformador_13200V')
        
        query = f"""
            SELECT {', '.join(select_cols)}
            FROM CONSUMO_kWh_ISAGEN
            WHERE fecha >= ? AND fecha <= ?
            ORDER BY fecha, Hora
        """
        df = pd.read_sql_query(query, conn, params=(fecha_ini, fecha_fin))
        conn.close()
        if df.empty:
            return jsonify({'error': 'No hay datos en el rango'}), 400
        
        df['fecha'] = pd.to_datetime(df['fecha'])
        df['hora_num'] = df['Hora'].astype(str).str.extract(r'(\d+)')[0].astype(int)
        
        es_un_solo_dia = (df['fecha'].dt.date.nunique() == 1)
        
        if es_un_solo_dia:
            fecha_unica = df['fecha'].iloc[0].strftime('%Y-%m-%d')
            valores_por_hora = {h: {'33000': 0, '13200': 0} for h in range(24)}
            for _, row in df.iterrows():
                h = row['hora_num']
                if '33000' in transformadores and 'Activa_transformador_33000V' in row:
                    val = row['Activa_transformador_33000V']
                    if pd.notna(val):
                        valores_por_hora[h]['33000'] += float(val)
                if '13200' in transformadores and 'Activa_transformador_13200V' in row:
                    val = row['Activa_transformador_13200V']
                    if pd.notna(val):
                        valores_por_hora[h]['13200'] += float(val)
            
            ultima_hora = 0
            for h in range(23, -1, -1):
                if (('33000' in transformadores and valores_por_hora[h]['33000'] > 0) or
                    ('13200' in transformadores and valores_por_hora[h]['13200'] > 0)):
                    ultima_hora = h
                    break
            horas = list(range(ultima_hora + 1))
            labels = [f"{h}:00" for h in horas]
            datasets = []
            if '33000' in transformadores:
                datasets.append({'label': 'Transformador 33000V', 'data': [valores_por_hora[h]['33000'] for h in horas], 'borderColor': '#3b82f6', 'backgroundColor': 'transparent'})
            if '13200' in transformadores:
                datasets.append({'label': 'Transformador 13200V', 'data': [valores_por_hora[h]['13200'] for h in horas], 'borderColor': '#ef4444', 'backgroundColor': 'transparent'})
            tabla = []
            for h in horas:
                fila = {'Hora': f"{h}:00"}
                if '33000' in transformadores:
                    fila['33000V'] = valores_por_hora[h]['33000']
                if '13200' in transformadores:
                    fila['13200V'] = valores_por_hora[h]['13200']
                tabla.append(fila)
            return jsonify(convertir_a_nativo({'success': True, 'modo': 'dia', 'labels': labels, 'datasets': datasets, 'tabla': tabla, 'unidades': 'kWh'}))
        else:
            df['fecha_str'] = df['fecha'].dt.strftime('%Y-%m-%d')
            if '33000' in transformadores and '13200' in transformadores:
                df_agrupado = df.groupby('fecha_str').agg({'Activa_transformador_33000V': 'sum', 'Activa_transformador_13200V': 'sum'}).reset_index()
            elif '33000' in transformadores:
                df_agrupado = df.groupby('fecha_str').agg({'Activa_transformador_33000V': 'sum'}).reset_index()
                df_agrupado['Activa_transformador_13200V'] = 0
            else:
                df_agrupado = df.groupby('fecha_str').agg({'Activa_transformador_13200V': 'sum'}).reset_index()
                df_agrupado['Activa_transformador_33000V'] = 0
            df_agrupado = df_agrupado.sort_values('fecha_str')
            labels = df_agrupado['fecha_str'].tolist()
            datasets = []
            if '33000' in transformadores:
                datasets.append({'label': 'Transformador 33000V', 'data': df_agrupado['Activa_transformador_33000V'].fillna(0).tolist(), 'borderColor': '#3b82f6', 'backgroundColor': 'transparent'})
            if '13200' in transformadores:
                datasets.append({'label': 'Transformador 13200V', 'data': df_agrupado['Activa_transformador_13200V'].fillna(0).tolist(), 'borderColor': '#ef4444', 'backgroundColor': 'transparent'})
            tabla = []
            for _, row in df_agrupado.iterrows():
                fila = {'Fecha': row['fecha_str']}
                if '33000' in transformadores:
                    fila['33000V'] = row['Activa_transformador_33000V']
                if '13200' in transformadores:
                    fila['13200V'] = row['Activa_transformador_13200V']
                tabla.append(fila)
            return jsonify(convertir_a_nativo({'success': True, 'modo': 'rango', 'labels': labels, 'datasets': datasets, 'tabla': tabla, 'unidades': 'kWh'}))
    except Exception as e:
        print(f"Error /api/isagen: {e}")
        return jsonify({'error': str(e)}), 500

# ===================== API PARA COMPARATIVAS (ISAGEN vs PLANTA) =====================
@app.route('/api/comparaciones')
def get_comparaciones():
    try:
        fecha_ini = request.args.get('fecha_ini')
        fecha_fin = request.args.get('fecha_fin')
        if not fecha_ini or not fecha_fin:
            return jsonify({'error': 'Fechas requeridas'}), 400
        
        conn = get_db_connection()
        if not conn:
            return jsonify({'error': 'Error de conexión'}), 500
        
        # Datos ISAGEN
        query_isagen = f"""
            SELECT fecha, Hora, Activa_transformador_33000V, Activa_transformador_13200V
            FROM CONSUMO_kWh_ISAGEN
            WHERE fecha >= ? AND fecha <= ?
            ORDER BY fecha, Hora
        """
        df_isagen = pd.read_sql_query(query_isagen, conn, params=(fecha_ini, fecha_fin))
        
        # Datos Planta (TRF1, TRF2 y Acople)
        query_planta = f"""
            SELECT Fecha, hora, transformador_principal_trf1, transformador_principal_trf2, Energia_Subestacion_Acople
            FROM {DB_CONFIG['table']}
            WHERE Fecha >= ? AND Fecha <= ?
            ORDER BY Fecha, hora
        """
        df_planta = pd.read_sql_query(query_planta, conn, params=(fecha_ini, fecha_fin))
        conn.close()
        
        if df_isagen.empty and df_planta.empty:
            return jsonify({'error': 'No hay datos en el rango'}), 400
        
        fecha_inicio = datetime.strptime(fecha_ini, '%Y-%m-%d').date()
        fecha_final = datetime.strptime(fecha_fin, '%Y-%m-%d').date()
        es_un_solo_dia = (fecha_inicio == fecha_final)
        
        if es_un_solo_dia:
            # Modo día: agrupar por hora
            df_isagen['hora_num'] = df_isagen['Hora'].astype(str).str.extract(r'(\d+)')[0].astype(int)
            df_isagen_grouped = df_isagen.groupby('hora_num').agg({'Activa_transformador_33000V': 'sum', 'Activa_transformador_13200V': 'sum'}).reset_index()
            df_isagen_grouped = df_isagen_grouped.sort_values('hora_num')
            labels = [f"{h}:00" for h in df_isagen_grouped['hora_num'].tolist()]
            isagen_33000 = df_isagen_grouped['Activa_transformador_33000V'].tolist()
            isagen_13200 = df_isagen_grouped['Activa_transformador_13200V'].tolist()
            
            df_planta['hora_num'] = df_planta['hora'].astype(str).str.extract(r'(\d+)')[0].astype(int)
            df_planta_grouped = df_planta.groupby('hora_num').agg({'transformador_principal_trf1': 'sum', 'transformador_principal_trf2': 'sum', 'Energia_Subestacion_Acople': 'sum'}).reset_index()
            df_planta_grouped = df_planta_grouped.sort_values('hora_num')
            hora_dict_planta = {row['hora_num']: row for _, row in df_planta_grouped.iterrows()}
            planta_trf_sum = [ (hora_dict_planta.get(h, {}).get('transformador_principal_trf1', 0) + hora_dict_planta.get(h, {}).get('transformador_principal_trf2', 0)) for h in df_isagen_grouped['hora_num'] ]
            acople = [ hora_dict_planta.get(h, {}).get('Energia_Subestacion_Acople', 0) for h in df_isagen_grouped['hora_num'] ]
        else:
            # Modo rango: agrupar por día
            df_isagen['fecha'] = pd.to_datetime(df_isagen['fecha']).dt.date
            df_isagen_daily = df_isagen.groupby('fecha').agg({'Activa_transformador_33000V': 'sum', 'Activa_transformador_13200V': 'sum'}).reset_index()
            df_isagen_daily = df_isagen_daily.sort_values('fecha')
            labels = [d.strftime('%Y-%m-%d') for d in df_isagen_daily['fecha']]
            isagen_33000 = df_isagen_daily['Activa_transformador_33000V'].tolist()
            isagen_13200 = df_isagen_daily['Activa_transformador_13200V'].tolist()
            
            df_planta['Fecha'] = pd.to_datetime(df_planta['Fecha']).dt.date
            df_planta_daily = df_planta.groupby('Fecha').agg({'transformador_principal_trf1': 'sum', 'transformador_principal_trf2': 'sum', 'Energia_Subestacion_Acople': 'sum'}).reset_index()
            df_planta_daily = df_planta_daily.sort_values('Fecha')
            fecha_dict_planta = {row['Fecha']: row for _, row in df_planta_daily.iterrows()}
            planta_trf_sum = [ (fecha_dict_planta.get(d, {}).get('transformador_principal_trf1', 0) + fecha_dict_planta.get(d, {}).get('transformador_principal_trf2', 0)) for d in df_isagen_daily['fecha'] ]
            acople = [ fecha_dict_planta.get(d, {}).get('Energia_Subestacion_Acople', 0) for d in df_isagen_daily['fecha'] ]
        
        return jsonify(convertir_a_nativo({
            'success': True,
            'labels': labels,
            'isagen_33000': isagen_33000,
            'isagen_13200': isagen_13200,
            'planta_trf_sum': planta_trf_sum,
            'acople': acople
        }))
    except Exception as e:
        print(f"Error en /api/comparaciones: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)