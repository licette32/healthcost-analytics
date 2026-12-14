# Análisis del dashboard

Dashboard de Metabase con cinco pestañas (cuatro del TP más una de segmentación, opcional) y cuatro filtros globales: Año, Tipo de atención, Aseguradora y Género. Las cifras están en USD. "Histórico" es el dataset completo (Synthea, pacientes sintéticos de Massachusetts); "2011-2019" es el período con volumen comparable entre años.

## 1. KPIs

Pregunta: ¿cuánto cuesta la atención, cómo se compone y cómo se concentra?

| Tarjeta | Valor de control |
|---|---|
| Costo total (histórico) | 279.457.727,77 |
| Costo por encuentro | 5.239 |
| Pacientes | 1.171 |
| Encuentros | 53.346 |
| % cubierto (histórico) | 25,4 % |
| Composición del costo | Consulta 2,46 % · Procedimientos 61,72 % · Medicamentos 35,82 % |

Tipo de atención en 2011-2019 (% de encuentros / % del costo):

| Tipo | % encuentros | % costo |
|---|---|---|
| Ambulatoria | 39,1 | 56,8 |
| Consultorio externo | 18,1 | 12,8 |
| Control de salud | 29,4 | 12,2 |
| Urgencia | 4,9 | 7,4 |
| Internación | 3,8 | 5,5 |
| Emergencia | 4,6 | 5,3 |

Concentración: el decil de pacientes de mayor costo acumula el 58 % del costo de 2011-2019. Los deciles siguientes aportan 19,4; 8,8; 5,3; 3,6; 2,3; 1,5; 0,7; 0,4 y 0,2 %.

Lectura: los procedimientos explican casi dos tercios del gasto. Las atenciones ambulatorias concentran más costo que su peso en encuentros, y los controles de salud son frecuentes pero baratos. El gasto está muy concentrado en pocos pacientes.

## 2. Operación (2011-2019)

Pregunta: ¿cómo evoluciona el costo y qué lo mueve?

| Tarjeta | Valor de control |
|---|---|
| Costo anual por componente, 2016 (M) | Consulta 0,4 · Medicamentos 2,5 · Procedimientos 16,7 · Total 19,6 |
| Costo anual por componente, 2019 (M) | Consulta 0,4 · Medicamentos 1,9 · Procedimientos 12,4 · Total ≈14,6 |
| Encuentros por año | 2.979 (primer año) a 2.919 (2019) |
| Costo por encuentro | 5.830 (2011) a 5.014 (2019) |
| Costo por paciente por edad | 0-17: 85.330 · 18-39: 138.298 · 40-64: 83.312 · 65 o más: 209.887 |

Lectura: la baja de unos 5 millones entre 2016 y 2019 viene casi toda de procedimientos (unos 4,3 M); medicamentos aporta unos 0,6 M y consulta no cambia. Ese descenso de medicamentos está sesgado, porque el costo de las recetas recientes está subestimado (ver Definiciones). Con datos sintéticos no se puede determinar la causa.

## 3. Clínico (2011-2019)

Pregunta: ¿qué procedimientos, medicamentos, diagnósticos y organizaciones concentran el volumen?

| Tarjeta | Valor de control |
|---|---|
| Procedimiento con más costo | Electrical cardioversion, 24,4 M |
| Medicamento con más costo | Simvastatin 10 MG Oral Tablet, 2,6 M |
| Diagnóstico más frecuente | Viral sinusitis, 986 |
| Organización con más costo | Hallmark Health System, 8,0 M |

Los diagnósticos se ordenan por frecuencia porque no tienen costo asociado.

## 4. Cobertura y geografía (2011-2019)

Pregunta: ¿quién paga y dónde queda el costo sin cubrir?

| Tarjeta | Valor de control |
|---|---|
| % cubierto por aseguradora | Medicaid 69,6 · Blue Cross Blue Shield 69,1 · Medicare 65,9 · Dual Eligible 48,8 · Cigna 15,7 · Aetna 11,3 · Anthem 10,7 · UnitedHealthcare 9,0 · Humana 8,0 · Sin seguro 0 |
| Monto no cubierto | Sin seguro 4,5 M · UnitedHealthcare 2,0 M · Humana 2,0 M · Medicare 1,8 M |
| Tipo de cobertura | Público 43,2 % · Privado 40,2 % · Sin seguro 16,6 % (total 159,5 M) |
| Costo por paciente por condado | Hampshire 258.729 (el más alto) a Dukes 34.936 (el más bajo, ver nota) |

Nota: completar el valor exacto de Dukes mirando la tarjeta (en el control figuraba 34,9 mil).

Lectura: el seguro público cubre una proporción alta del costo que le corresponde; los seguros privados cubren poco. El mayor monto sin cubrir está en los pacientes sin seguro.

## 5. Segmentación (bonus, histórico)

Pregunta: ¿qué perfiles de pacientes existen según su utilización y costo?

Agrupamiento K-Means con k = 4 (notebook 02). Es aprendizaje no supervisado y descriptivo: no predice, y usa el historial completo de costos. La silueta es 0,286, lo que indica una estructura débil (más un continuo que grupos nítidos); se mantiene k = 4 por interpretabilidad.

| Segmento | Pacientes | % pacientes | % costo | Costo medio | Encuentros (prom.) | % fallecidos | % encuentros agudos |
|---|---|---|---|---|---|---|---|
| Alto costo | 41 | 3,5 | 8,3 | 563.745 | 88,3 | 46,3 | 41,1 |
| Moderado-alto | 234 | 20,0 | 39,5 | 471.640 | 59,2 | 9,8 | 6,7 |
| Moderado | 404 | 34,5 | 47,6 | 329.065 | 69,8 | 24,8 | 11,7 |
| Bajo costo / baja utilización | 492 | 42,0 | 4,7 | 26.500 | 15,6 | 5,9 | 7,7 |

"Agudos" = urgencia, emergencia e internación. En el segmento Moderado-alto, el 85,6 % del costo es de procedimientos (12,8 % medicamentos, 1,6 % consulta).

Aclaración: el 58 % del decil superior (pestaña 1) y el 8,3 % del segmento Alto costo son medidas distintas. El primero ordena por costo acumulado 2011-2019; el segundo agrupa por varias variables sobre todo el histórico.

## Definiciones

- `full_cost` = consulta + procedimientos + medicamentos.
- El costo de un medicamento se atribuye al encuentro en que empieza la receta, de forma acumulada; por eso el costo de las recetas recientes está subestimado.
- Los procedimientos no tienen cobertura registrada: el % cubierto se calcula sobre consulta y medicamentos.
- Conciliación entre `public` y `analytics`: diferencia 0 en los 8 controles.

## Limitaciones

- Datos sintéticos: las conclusiones describen el dataset, no el sistema de salud real.
- Hay encuentros duplicados (371) y encuentros de más de 30 días (178); se conservaron y están documentados en el informe.
- El 81 % de los prestadores (4.751) no tiene encuentros, así que no se pueden evaluar.
- Los promedios por condado con pocos pacientes son inestables.
- La segmentación es descriptiva y de estructura débil.

## Cómo se reconstruye

1. Levantar los servicios con Docker Compose y completar `.env` a partir de `.env.sample`.
2. Ejecutar el notebook `01_limpieza_etl.ipynb` (carga `public` y `analytics`).
3. Ejecutar `02_ml_segmentacion.ipynb` (llena `analytics.patient_segments`).
4. Sincronizar la base en Metabase.
5. Ejecutar `python metabase/crear_dashboard.py`.

Aviso: el notebook 01 recrea el esquema `analytics`, por lo que la tabla de segmentos queda vacía hasta volver a correr el notebook 02.