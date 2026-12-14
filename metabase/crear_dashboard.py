# Dashboard de HealthCost en Metabase usando API.
# Requisito: haber corrido el notebook 01 (y el 02 para la pestaña de segmentación).
# Uso:  python metabase/crear_dashboard.py
# Pide mail y contraseña de Metabase al ejecutar (o toma METABASE_USER / METABASE_PASSWORD del entorno).

import getpass
import json
import os
import time
import urllib.error
import urllib.request

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

URL = os.environ.get('METABASE_URL', 'http://localhost:4000')
NOMBRE_DASHBOARD = 'HealthCost Analytics - script'
TOKEN = None


def api(metodo, ruta, datos=None):
    req = urllib.request.Request(URL + ruta, method=metodo)
    req.add_header('Content-Type', 'application/json')
    if TOKEN:
        req.add_header('X-Metabase-Session', TOKEN)
    cuerpo = json.dumps(datos).encode() if datos is not None else None
    try:
        with urllib.request.urlopen(req, cuerpo) as r:
            texto = r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f'{metodo} {ruta} -> {e.code}: {e.read().decode(errors="replace")[:1500]}')
    return json.loads(texto) if texto else None



# Colores. Procedimientos verde oscuro, medicamentos verde medio, consulta gris.
# Los verdes se usan solo para los componentes del costo. Lo demás va en verde azulado.
V_OSCURO, V_MEDIO, GRIS, OCRE = '#1F5E46', '#5BAA85', '#B8C0C8', '#D9A441'
T_OSCURO, T_CLARO = '#2F6F7E', '#9CCBD3'

# Filtros globales: clave -> (nombre, tabla, campo, tipo de widget)
FILTROS = {
    'anio': ('Año', 'dim_date', 'year', 'number/='),
    'tipo': ('Tipo de atención', 'fact_encounters', 'encounter_class_name', 'string/='),
    'aseguradora': ('Aseguradora', 'dim_payer', 'name', 'string/='),
    'genero': ('Género', 'dim_patient', 'gender', 'string/='),
}

# Las tablas van sin alias: Metabase arma el filtro con el nombre real de la tabla.
DESDE = '''FROM analytics.fact_encounters
LEFT JOIN analytics.dim_date ON dim_date.date_id = fact_encounters.encounter_date_id
LEFT JOIN analytics.dim_payer ON dim_payer.payer_id = fact_encounters.payer_id
LEFT JOIN analytics.dim_patient ON dim_patient.patient_id = fact_encounters.patient_id
'''
ORG = 'LEFT JOIN analytics.dim_organization ON dim_organization.organization_id = fact_encounters.organization_id\n'
DET = 'JOIN analytics.fact_clinical_detail ON fact_clinical_detail.encounter_id = fact_encounters.encounter_id\n'
FILTROS_SQL = '[[AND {{anio}}]] [[AND {{tipo}}]] [[AND {{aseguradora}}]] [[AND {{genero}}]]\n'
HIST = 'WHERE TRUE ' + FILTROS_SQL                      # todo el dataset
PERIODO = 'WHERE dim_date.periodo_parejo ' + FILTROS_SQL  # 2011-2019
SIN_SEGURO = "CASE WHEN dim_payer.name = 'NO_INSURANCE' THEN 'Sin seguro' ELSE dim_payer.name END"

def nombre_corto(campo, largo):
    return f"CASE WHEN LENGTH({campo}) > {largo + 3} THEN LEFT({campo}, {largo}) || '...' ELSE {campo} END"



# Consultas
Q_COSTO = 'SELECT SUM(fact_encounters.full_cost) AS costo_total\n' + DESDE + HIST
Q_PROM = 'SELECT ROUND(AVG(fact_encounters.full_cost), 0) AS costo_prom_encuentro\n' + DESDE + HIST
Q_PACIENTES = 'SELECT COUNT(DISTINCT fact_encounters.patient_id) AS pacientes\n' + DESDE + HIST
Q_ENCUENTROS = 'SELECT COUNT(*) AS encuentros\n' + DESDE + HIST
Q_CUBIERTO = ('SELECT ROUND(100 * SUM(fact_encounters.payer_coverage_total) / NULLIF(SUM(fact_encounters.coverable_cost), 0), 1) AS pct_cubierto\n'
              + DESDE + HIST)

Q_COMPOSICION = ('SELECT x.componente, SUM(x.costo) AS costo\n' + DESDE +
                 "CROSS JOIN LATERAL (VALUES ('Procedimientos', fact_encounters.procedures_cost),\n"
                 "                          ('Medicamentos', fact_encounters.medications_cost),\n"
                 "                          ('Consulta', fact_encounters.base_encounter_cost)) AS x (componente, costo)\n"
                 + HIST + 'GROUP BY 1\nORDER BY 2 DESC')

Q_TIPO = ('SELECT fact_encounters.encounter_class_name AS tipo,\n'
          '       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS "% de encuentros",\n'
          '       ROUND(100.0 * SUM(fact_encounters.full_cost) / SUM(SUM(fact_encounters.full_cost)) OVER (), 1) AS "% del costo"\n'
          + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 3 DESC')

Q_DECILES = ('WITH por_paciente AS (\n  SELECT fact_encounters.patient_id, SUM(fact_encounters.full_cost) AS costo\n  '
             + DESDE.replace('\n', '\n  ') + PERIODO.replace('\n', '\n  ') +
             'GROUP BY 1\n), deciles AS (\n  SELECT costo, NTILE(10) OVER (ORDER BY costo DESC) AS decil\n  FROM por_paciente\n)\n'
             'SELECT \'Decil \' || decil AS grupo,\n'
             '       ROUND(100 * SUM(costo) / SUM(SUM(costo)) OVER (), 1) AS "% del costo"\n'
             'FROM deciles\nGROUP BY decil\nORDER BY decil')

Q_COSTO_ANUAL = ('SELECT dim_date.year::text AS anio,\n'
                 '       ROUND(SUM(fact_encounters.procedures_cost) / 1000000, 1) AS "Procedimientos",\n'
                 '       ROUND(SUM(fact_encounters.medications_cost) / 1000000, 1) AS "Medicamentos",\n'
                 '       ROUND(SUM(fact_encounters.base_encounter_cost) / 1000000, 1) AS "Consulta"\n'
                 + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 1')

Q_ENC_ANIO = ('SELECT dim_date.year::text AS anio, COUNT(*) AS "Encuentros"\n' + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 1')

Q_COSTO_ENC = ('SELECT dim_date.year::text AS anio, ROUND(AVG(fact_encounters.full_cost), 0) AS "Costo por encuentro (USD)"\n'
               + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 1')

Q_EDAD = ('SELECT fact_encounters.age_group AS edad,\n'
          '       ROUND(SUM(fact_encounters.full_cost) / COUNT(DISTINCT fact_encounters.patient_id)) AS "Costo por paciente (USD)"\n'
          + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 1')

Q_PROCS = ('SELECT ' + nombre_corto('fact_clinical_detail.description', 40) + ' AS procedimiento,\n'
           '       ROUND(SUM(fact_clinical_detail.cost)) AS "Costo (USD)"\n' + DESDE + DET + PERIODO +
           "AND fact_clinical_detail.item_type = 'Procedimiento'\n"
           'GROUP BY fact_clinical_detail.description\nORDER BY 2 DESC\nLIMIT 10')

Q_MEDS = ('SELECT ' + nombre_corto('fact_clinical_detail.description', 35) + ' AS medicamento,\n'
          '       ROUND(SUM(fact_clinical_detail.cost)) AS "Costo (USD)"\n' + DESDE + DET + PERIODO +
          "AND fact_clinical_detail.item_type = 'Medicamento'\n"
          'GROUP BY fact_clinical_detail.description\nORDER BY 2 DESC\nLIMIT 10')

Q_DIAG = ('SELECT ' + nombre_corto('fact_clinical_detail.description', 40) + ' AS diagnostico,\n'
          '       COUNT(DISTINCT fact_clinical_detail.encounter_id) AS "Encuentros"\n' + DESDE + DET + PERIODO +
          "AND fact_clinical_detail.item_type = 'Diagnostico'\n"
          'GROUP BY fact_clinical_detail.description\nORDER BY 2 DESC\nLIMIT 10')

Q_ORGS = ('SELECT ' + nombre_corto('dim_organization.name', 32) + ' AS organizacion, ROUND(SUM(fact_encounters.full_cost)) AS "Costo (USD)"\n'
          + DESDE + ORG + PERIODO + 'GROUP BY dim_organization.name\nORDER BY 2 DESC\nLIMIT 10')

Q_PCT_CUBIERTO = ('SELECT ' + SIN_SEGURO + ' AS aseguradora,\n'
                  '       ROUND(100 * SUM(fact_encounters.payer_coverage_total) / NULLIF(SUM(fact_encounters.coverable_cost), 0), 1) AS "% cubierto"\n'
                  + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 2 DESC NULLS LAST')

Q_NO_CUBIERTO = ('SELECT ' + SIN_SEGURO + ' AS aseguradora,\n'
                 '       ROUND(SUM(fact_encounters.coverable_cost - fact_encounters.payer_coverage_total)) AS "No cubierto (USD)"\n'
                 + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 2 DESC')

Q_COBERTURA = ('SELECT dim_payer.payer_type AS tipo, SUM(fact_encounters.full_cost) AS costo\n' + DESDE + PERIODO +
               'GROUP BY 1\nORDER BY 2 DESC')

Q_CONDADOS = ('SELECT dim_patient.county AS condado,\n'
              '       ROUND(SUM(fact_encounters.full_cost) / COUNT(DISTINCT fact_encounters.patient_id)) AS "Costo por paciente (USD)"\n'
              + DESDE + PERIODO + 'GROUP BY 1\nORDER BY 2 DESC')

Q_MAPA = ('WITH por_paciente AS (\n  SELECT dim_patient.patient_id, SUM(fact_encounters.full_cost) AS costo\n  '
          + DESDE.replace('\n', '\n  ') + PERIODO.replace('\n', '\n  ') +
          'GROUP BY 1\n)\n'
          'SELECT INITCAP(p.city) AS ciudad, AVG(p.lat) AS lat, AVG(p.lon) AS lon,\n'
          '       COUNT(*) AS pacientes, SUM(c.costo) AS costo\n'
          'FROM por_paciente c\nJOIN analytics.dim_patient p ON p.patient_id = c.patient_id\nGROUP BY 1')

# Segmentación (histórico, sin filtros)
Q_SEG = ('SELECT segment_name AS segmento,\n'
         '       ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS "% de pacientes",\n'
         '       ROUND(100.0 * SUM(costo_total) / SUM(SUM(costo_total)) OVER (), 1) AS "% del costo"\n'
         'FROM analytics.patient_segments\n'
         'GROUP BY 1\nORDER BY SUM(costo_total) / COUNT(*) DESC')

Q_SEG_DET = ('SELECT s.segment_name AS "Segmento", COUNT(*) AS "Pacientes",\n'
             '       ROUND(AVG(s.costo_total)) AS "Costo medio (USD)",\n'
             '       ROUND(AVG(s.encounter_count), 1) AS "Encuentros medios",\n'
             '       ROUND(100.0 * AVG(p.is_deceased::int), 1) AS "% fallecidos"\n'
             'FROM analytics.patient_segments s\nJOIN analytics.dim_patient p ON p.patient_id = s.patient_id\n'
             'GROUP BY 1\nORDER BY 3 DESC')

Q_SEG_COMP = ('SELECT s.segment_name AS segmento,\n'
              '       ROUND(100.0 * SUM(f.procedures_cost) / SUM(f.full_cost), 1) AS "Procedimientos",\n'
              '       ROUND(100.0 * SUM(f.medications_cost) / SUM(f.full_cost), 1) AS "Medicamentos",\n'
              '       ROUND(100.0 * SUM(f.base_encounter_cost) / SUM(f.full_cost), 1) AS "Consulta"\n'
              'FROM analytics.patient_segments s\nJOIN analytics.fact_encounters f ON f.patient_id = s.patient_id\n'
              'GROUP BY 1\nORDER BY SUM(f.full_cost) / COUNT(DISTINCT s.patient_id) DESC')

Q_SEG_AGUDOS = ('SELECT s.segment_name AS segmento,\n'
                "       ROUND(100.0 * COUNT(*) FILTER (WHERE f.encounter_class_name IN ('Urgencia', 'Emergencia', 'Internación'))\n"
                '             / COUNT(*), 1) AS "% de encuentros de urgencia, emergencia o internación"\n'
                'FROM analytics.patient_segments s\nJOIN analytics.fact_encounters f ON f.patient_id = s.patient_id\n'
                'GROUP BY 1\nORDER BY SUM(f.full_cost) / COUNT(DISTINCT s.patient_id) DESC')


# Formato y gráficos
USD = {'number_style': 'currency', 'currency': 'USD', 'currency_style': 'symbol', 'decimals': 0}
PCT = {'suffix': ' %', 'decimals': 1}


def barras(dim, metricas, colores, apilado=False, valores=True, compacto=False, dentro=False):
    v = {'graph.dimensions': [dim], 'graph.metrics': metricas, 'graph.show_values': valores,
         'graph.x_axis.labels_enabled': False, 'graph.y_axis.labels_enabled': False,
         'series_settings': {m: {'color': c} for m, c in zip(metricas, colores)}}
    if apilado:
        v['stackable.stack_type'] = 'stacked'
    if compacto:
        v['graph.label_value_formatting'] = 'compact'
    if dentro:
        v['graph.show_stack_values'] = 'series'
    return v


def formato(**columnas):
    return {'column_settings': {json.dumps(['name', c], separators=(',', ':')): f for c, f in columnas.items()}}


# (titulo, tipo, consulta, ajustes, columna, fila, ancho, alto)
PESTANIAS = {
    'KPIs Ejecutivos': [
        ('Costo total histórico (USD)', 'scalar', Q_COSTO,
         {**formato(costo_total=USD), 'scalar.compact_primary_number': False}, 0, 0, 7, 3),
        ('Costo por encuentro (USD)', 'scalar', Q_PROM, formato(costo_prom_encuentro=USD), 7, 0, 5, 3),
        ('Pacientes histórico', 'scalar', Q_PACIENTES, {}, 12, 0, 4, 3),
        ('Encuentros histórico', 'scalar', Q_ENCUENTROS, {}, 16, 0, 4, 3),
        ('% cubierto histórico', 'scalar', Q_CUBIERTO, formato(pct_cubierto=PCT), 20, 0, 4, 3),
        ('Composición del costo (histórico)', 'pie', Q_COMPOSICION,
         {'pie.dimension': 'componente', 'pie.metric': 'costo', 'pie.percent_visibility': 'legend',
          'pie.colors': {'Procedimientos': V_OSCURO, 'Medicamentos': V_MEDIO, 'Consulta': GRIS}}, 0, 3, 9, 8),
        ('Encuentros vs costo por tipo de atención (%, 2011-2019)', 'bar', Q_TIPO,
         barras('tipo', ['% de encuentros', '% del costo'], [T_CLARO, T_OSCURO]), 9, 3, 15, 8),
        ('Concentración del costo por decil de pacientes (% del costo, 2011-2019)', 'bar', Q_DECILES,
         barras('grupo', ['% del costo'], [T_OSCURO]), 0, 11, 24, 8),
    ],
    'Operación y Tendencias': [
        ('Costo anual por componente (2011-2019, USD millones)', 'bar', Q_COSTO_ANUAL,
         barras('anio', ['Procedimientos', 'Medicamentos', 'Consulta'], [V_OSCURO, V_MEDIO, GRIS], apilado=True, valores=False), 0, 0, 12, 8),
        ('Encuentros por año (2011-2019)', 'line', Q_ENC_ANIO, barras('anio', ['Encuentros'], [T_OSCURO]), 12, 0, 12, 8),
        ('Costo por encuentro por año (2011-2019, USD)', 'line', Q_COSTO_ENC,
         barras('anio', ['Costo por encuentro (USD)'], [T_OSCURO]), 0, 8, 12, 8),
        ('Costo por paciente según tramo de edad (2011-2019, USD)', 'bar', Q_EDAD,
         barras('edad', ['Costo por paciente (USD)'], [T_OSCURO], compacto=True), 12, 8, 12, 8),
    ],
    'Clínico y Rankings': [
        ('Top 10 procedimientos por costo (2011-2019, USD)', 'row', Q_PROCS, barras('procedimiento', ['Costo (USD)'], [V_OSCURO], compacto=True), 0, 0, 12, 9),
        ('Top 10 medicamentos por costo (2011-2019, USD)', 'row', Q_MEDS, barras('medicamento', ['Costo (USD)'], [V_MEDIO], compacto=True), 12, 0, 12, 9),
        ('Top 10 diagnósticos por frecuencia (2011-2019)', 'row', Q_DIAG, barras('diagnostico', ['Encuentros'], [T_CLARO]), 0, 9, 12, 9),
        ('Top 10 organizaciones por costo (2011-2019, USD)', 'row', Q_ORGS, barras('organizacion', ['Costo (USD)'], [T_OSCURO], compacto=True), 12, 9, 12, 9),
    ],
    'Cobertura y Geografía': [
        ('% cubierto por aseguradora (2011-2019)', 'row', Q_PCT_CUBIERTO, barras('aseguradora', ['% cubierto'], [T_OSCURO]), 0, 0, 8, 8),
        ('Monto no cubierto por aseguradora (2011-2019, USD)', 'row', Q_NO_CUBIERTO, barras('aseguradora', ['No cubierto (USD)'], [OCRE], compacto=True), 8, 0, 8, 8),
        ('Costo por tipo de cobertura (2011-2019)', 'pie', Q_COBERTURA,
         {'pie.dimension': 'tipo', 'pie.metric': 'costo', 'pie.percent_visibility': 'legend',
          'pie.colors': {'Público': T_OSCURO, 'Privado': T_CLARO, 'Sin seguro': OCRE}}, 16, 0, 8, 8),
        ('Pacientes por ciudad (2011-2019)', 'map', Q_MAPA,
         {'map.type': 'pin', 'map.pin_type': 'markers', 'map.latitude_column': 'lat', 'map.longitude_column': 'lon'}, 0, 8, 12, 9),
        ('Costo por paciente según condado (2011-2019, USD)', 'row', Q_CONDADOS,
         barras('condado', ['Costo por paciente (USD)'], [T_OSCURO], compacto=True), 12, 8, 12, 9),
    ],
    'Segmentación': [
        ('Pacientes vs costo por segmento (histórico)', 'row', Q_SEG,
         barras('segmento', ['% de pacientes', '% del costo'], [T_CLARO, T_OSCURO]), 0, 0, 12, 8),
        ('Composición del costo por segmento (histórico, %)', 'row', Q_SEG_COMP,
         barras('segmento', ['Procedimientos', 'Medicamentos', 'Consulta'], [V_OSCURO, V_MEDIO, GRIS], apilado=True, dentro=True), 12, 0, 12, 8),
        ('Encuentros de urgencia, emergencia o internación por segmento (%)', 'row', Q_SEG_AGUDOS,
         barras('segmento', ['% de encuentros de urgencia, emergencia o internación'], [T_OSCURO]), 0, 8, 24, 6),
        ('Detalle por segmento (histórico)', 'table', Q_SEG_DET, {}, 0, 14, 24, 5),
    ],
}


def conectar():
    global TOKEN
    usuario = os.environ.get('METABASE_USER') or input('Mail de Metabase: ')
    clave = os.environ.get('METABASE_PASSWORD') or getpass.getpass('Contraseña de Metabase: ')
    props = api('GET', '/api/session/properties')
    if not props['has-user-setup']:
        api('POST', '/api/setup', {
            'token': props['setup-token'],
            'user': {'first_name': 'Admin', 'last_name': 'HealthCost', 'email': usuario, 'password': clave},
            'prefs': {'site_name': 'HealthCost Analytics', 'site_locale': 'es', 'allow_tracking': False}})
    TOKEN = api('POST', '/api/session', {'username': usuario, 'password': clave})['id']


def buscar_base():
    # usa la base que ya está conectada; si no hay ninguna, la crea con los datos del .env
    bases = [b for b in api('GET', '/api/database')['data'] if not b.get('is_sample')]
    nombre = os.environ.get('METABASE_DB_NAME')
    if nombre:
        bases = [b for b in bases if b['name'] == nombre]
    if len(bases) == 1:
        return bases[0]['id']
    if len(bases) > 1:
        raise SystemExit('Hay más de una base conectada: indicá el nombre en METABASE_DB_NAME.')
    nueva = api('POST', '/api/database', {
        'engine': 'postgres', 'name': 'HealthCost',
        'details': {'host': os.environ.get('DB_HOST', 'postgres-db'), 'port': 5432,
                    'dbname': os.environ['POSTGRES_DB'], 'user': os.environ['POSTGRES_USER'],
                    'password': os.environ['POSTGRES_PASSWORD'],
                    'schema-filters-type': 'inclusion', 'schema-filters-patterns': 'analytics'}})
    return nueva['id']


def main():
    conectar()
    api('PUT', '/api/setting/custom-formatting', {'value': {'type/Number': {'number_separators': ',.'}}})
    base = buscar_base()
    api('POST', f'/api/database/{base}/sync_schema')

    # espero a que Metabase conozca los campos que usan los filtros
    campos = {}
    for _ in range(60):
        tablas = api('GET', f'/api/database/{base}/metadata')['tables']
        campos = {(t['name'], f['name']): f['id'] for t in tablas for f in t['fields']}
        if all((t, c) in campos for _, t, c, _ in FILTROS.values()):
            break
        time.sleep(2)
    else:
        raise SystemExit('No encuentro las tablas de analytics: ¿corriste el notebook 01 y sincronizaste la base?')

    # los filtros muestran una lista de valores en vez de pedir que se escriban
    for _, t, c, _ in FILTROS.values():
        api('PUT', f'/api/field/{campos[(t, c)]}', {'has_field_values': 'list'})
        api('POST', f'/api/field/{campos[(t, c)]}/rescan_values')
        api('PUT', f"/api/field/{campos[('dim_date', 'year')]}", {'settings': {'number_separators': '.'}})    # el año no debe llevar separador de miles
        
    # si el script ya se corrió antes, archivo el dashboard anterior
    for d in api('GET', '/api/dashboard'):
        if d['name'] == NOMBRE_DASHBOARD and not d.get('archived'):
            api('PUT', f"/api/dashboard/{d['id']}", {'archived': True})
    coleccion = None  # se guarda en la raíz, sin crear colección

    etiquetas = {k: {'id': k, 'name': k, 'display-name': n, 'type': 'dimension',
                     'dimension': ['field', campos[(t, c)], None], 'widget-type': w}
                 for k, (n, t, c, w) in FILTROS.items()}

    dashcards, pestanias = [], []
    for i, (pestania, tarjetas) in enumerate(PESTANIAS.items()):
        pestanias.append({'id': -(i + 1), 'name': pestania})
        for titulo, tipo, sql, ajustes, x, y, ancho, alto in tarjetas:
            usa = {k: e for k, e in etiquetas.items() if '{{' + k + '}}' in sql}
            consulta = {'database': base, 'type': 'native', 'native': {'query': sql, 'template-tags': usa}}
            prueba = api('POST', '/api/dataset', consulta)
            if prueba.get('error'):
                raise SystemExit(f'{titulo}: {prueba["error"]}')
            card = api('POST', '/api/card', {'name': titulo, 'display': tipo, 'collection_id': coleccion,
                                             'dataset_query': consulta, 'visualization_settings': ajustes})
            dashcards.append({
                'id': -(len(dashcards) + 1), 'dashboard_tab_id': -(i + 1), 'card_id': card['id'],
                'col': x, 'row': y, 'size_x': ancho, 'size_y': alto, 'visualization_settings': {},
                'parameter_mappings': [{'parameter_id': k, 'card_id': card['id'],
                                        'target': ['dimension', ['template-tag', k]]} for k in usa]})

    tablero = api('POST', '/api/dashboard', {'name': NOMBRE_DASHBOARD, 'collection_id': coleccion})
    api('PUT', f"/api/dashboard/{tablero['id']}", {
        'width': 'full',
        'parameters': [{'id': k, 'name': n, 'slug': k, 'type': w, 'sectionId': w.split('/')[0]}
                       for k, (n, _, _, w) in FILTROS.items()],
        'tabs': pestanias, 'dashcards': dashcards})
    print(f'{len(dashcards)} gráficos. Dashboard: {URL}/dashboard/{tablero["id"]}')


if __name__ == '__main__':
    main()