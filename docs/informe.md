# Informe técnico — HealthCost Analytics

TP Final · Bootcamp Data & Cloud — Equipo: `[completar nombres]`
Repositorio: https://github.com/Monter89/healthcost-analytics

> **Convención:** las cifras del dashboard y de la segmentación están en `docs/analisis_dashboard.md`, con los valores de control y la lectura de cada tarjeta. En este informe se describe el criterio y la estructura, y se remite a ese archivo en lugar de repetir los números. Los valores entre `[ ]` corresponden a datos que todavía no existen (nombres, enlaces, infraestructura, capturas) y se completan al cierre.

## Resumen ejecutivo

Se construyó un pipeline que toma 8 tablas clínicas sintéticas de Synthea (pacientes, encuentros, condiciones, procedimientos, medicamentos, prestadores, organizaciones y pagadores), las limpia con Python/Pandas, las publica en PostgreSQL 16, las remodela en estrella y las expone en un dashboard de Metabase de cinco pestañas: las cuatro del análisis principal más una de segmentación opcional. El Notebook 02 segmenta a los pacientes con K-Means y persiste el resultado en `analytics.patient_segments`.

La conciliación entre `public` y `analytics` da diferencia 0 en los ocho controles. La mayor parte del costo no está en la consulta sino en los procedimientos y los medicamentos, y el gasto está muy concentrado en una parte de los pacientes. Los valores de control están en `docs/analisis_dashboard.md`.

## a) De qué trata la base

La base representa la actividad clínica y de cobertura de pacientes sintéticos de Massachusetts, generada con Synthea. Registra quién se atiende, con qué profesional y en qué organización, qué aseguradora cubre la atención y qué diagnósticos, procedimientos y medicamentos surgen de cada consulta. La tabla central es `encounters`, y a su alrededor se relacionan pacientes, prestadores, organizaciones y pagadores.

Hay una relación N:N entre pacientes y profesionales, resuelta mediante `encounters`: un paciente puede atenderse con varios profesionales y un profesional atender a muchos pacientes.

Synthea es un generador de pacientes sintéticos; no contiene datos reales de salud. La copia local está en `raw_data/*.csv` y no se versiona. No se usó S3 para respaldos; la migración a AWS se describe en la sección d).

| Tabla | Filas | Clave / relaciones |
|---|---|---|
| `organizations` | 1.119 | `organization_id` |
| `providers` | 5.855 | `provider_id`; FK `organization_id` |
| `payers` | 10 | `payer_id` |
| `patients` | 1.171 | `patient_id` |
| `encounters` | 53.346 | `encounter_id`; FK a `patient_id`, `organization_id`, `provider_id`, `payer_id` |
| `conditions` | 8.376 | `id` surrogate; FK a `patient_id`, `encounter_id` |
| `procedures` | 34.981 | `id` surrogate; FK a `patient_id`, `encounter_id` |
| `medications` | 42.989 | `id` surrogate; FK a `patient_id`, `payer_id`, `encounter_id` |

## b) Criterios del modelo

El criterio general fue separar dos capas: `public` conserva los CSV limpios con sus claves y relaciones, y `analytics` resuelve el costo por encuentro y las dimensiones para consultar. En `analytics`, cada encuentro es una fila, y los eventos clínicos se agregan antes de unirlos para no duplicar filas ni montos.

### Limpieza y carga — Notebook 01 (`notebooks/01_limpieza_etl.ipynb`)

Reglas aplicadas en el notebook:

1. **Renombre** a `snake_case` consistente con `sql/01_schema_public.sql` (`Id → organization_id`, `START → start_ts`, `TOTALCOST → total_cost`, etc.).
2. **Tipos:** fechas ISO con sufijo `Z` a `datetime` naive (UTC); costos con coerción numérica (`errors="coerce"`); ZIP como texto con `zfill(5)`; `code` como texto.
3. **Texto:** se quitan los dígitos pegados a nombres de pacientes y prestadores (no a organizaciones, donde los sufijos son legítimos). Donde Synthea reemplazó una coma por un doble espacio se restituye la coma. Se elimina el sufijo semántico final entre paréntesis de las descripciones y, para cada código, se unifica la descripción a la más frecuente. En `medications`, las filas con stop anterior a start quedan con stop en NULL, y en `organizations.phone` se conserva solo el primer número cuando vienen dos. También se hace strip y los textos vacíos pasan a null.
4. **Privacidad:** se descartan `SSN`, `DRIVERS` y `PASSPORT` de `patients`; no ingresan a la base.
5. **Claves y duplicados:** las claves naturales no tienen duplicados. `conditions`, `procedures` y `medications`, que no traen clave propia, reciben un `id` surrogate en PostgreSQL. Los encuentros duplicados por paciente, fecha, código y prestador se conservan porque tienen identificadores y registros hijos distintos; quedan registrados en los controles de calidad.
6. **Integridad:** antes de cargar se chequea que toda clave foránea tenga su fila padre (huérfanos de paciente, prestador, organización y pagador).
7. **Calidad:** además de costos negativos, `payer_coverage > total_claim_cost` y huérfanos, se registran como advertencia los stop anteriores a start en `medications` y `conditions`, los encuentros de más de 30 días y los duplicados conservados. También se informa que en todas las filas `total_claim_cost` coincide con el costo base del encuentro.

La salida son los CSV limpios en `clean_data/` (no versionados) y la carga en `public` vía SQLAlchemy, en orden de las claves foráneas: organizations, payers, patients, providers, encounters y, al final, conditions, procedures y medications.

### Modelo `analytics`

El DDL y la población están en `sql/02_schema_analytics.sql` y se ejecutan después de la carga en `public`.

- `fact_encounters` (una fila por encuentro): `full_cost` es la suma del **costo de la consulta** (`total_claim_cost`, que en este dataset coincide con el costo base del encuentro), los **procedimientos** (`SUM(base_cost)` por encuentro) y los **medicamentos** (`SUM(total_cost)` por encuentro). Los dos últimos componentes se agregan por `encounter_id` antes del join, porque cada encuentro tiene muchas filas de procedimientos y de medicamentos.
- Columnas derivadas en `fact_encounters`: `coverable_cost`, que suma solo consulta y medicamentos (los procedimientos no tienen cobertura registrada en el dataset); `payer_coverage_total`, que suma la cobertura del encuentro y la de medicamentos multiplicando `payer_coverage` por `dispenses`; `patient_cost_base`, que es `total_claim_cost - payer_coverage` del encuentro; `duration_minutes`, en NULL cuando el encuentro supera los 30 días; `age_group`, el tramo de edad del paciente a la fecha del encuentro (0 a 17, 18 a 39, 40 a 64, 65 o más); y `encounter_class_name`, el tipo de encuentro traducido para el dashboard (por ejemplo, `emergency` como Emergencia e `inpatient` como Internación).
- `fact_clinical_detail`: una fila por ítem clínico del encuentro (diagnóstico con costo 0, procedimiento con `base_cost` y medicamento con `total_cost`), enlazada por `encounter_id`. Sirve para los rankings por descripción sin volver a unir tablas de eventos.
- Dimensiones: `dim_patient` (con `is_deceased` derivado de `deathdate`), `dim_provider`, `dim_organization`, `dim_payer` (con `payer_type` derivado del pagador: Público, Privado o Sin seguro) y `dim_date`, con la serie de fechas de 1900-01-01 a 2035-12-31 y la marca `periodo_parejo` para 2011-2019.
- `patient_segments`: la crea este esquema y la llena el Notebook 02 (ver la sección de segmentación). Queda vacía hasta que ese notebook corre.
- Vistas de apoyo: `vw_monthly_kpis` y `vw_cost_by_payer`.

### Conciliación entre `public` y `analytics`

Al cerrar el ETL se comparan los totales de `public` contra el modelo `analytics` para encuentros, costo, detalle clínico y el resto de los conceptos controlados. La diferencia tiene que dar 0, y da 0 en los ocho controles. El detalle de los valores conciliados está en `docs/analisis_dashboard.md`.

Que el costo del encuentro casi no esté en el propio encuentro es el hallazgo central del modelo: los procedimientos y los medicamentos explican casi todo el gasto y la consulta solo una fracción mínima. Usar `total_claim_cost` como costo del encuentro subestimaría gravemente el gasto, porque ese campo es únicamente el costo base. La composición exacta está en `docs/analisis_dashboard.md`.

## c) Criterios del dashboard

El dashboard de Metabase se arma con el script `metabase/crear_dashboard.py` (API de Metabase): cinco pestañas, 25 tarjetas con SQL nativo y cuatro filtros globales (Año, Tipo de atención, Aseguradora y Género). Los KPI "histórico" responden al filtro de Año; las tarjetas rotuladas 2011-2019 están limitadas a ese período; la pestaña de Segmentación no responde a los filtros. `metabase/consultas_dashboard.sql` queda como consultas de control sin filtros, para verificar en pgAdmin. El dashboard vive en el volumen de Metabase, por eso el script lo reconstruye.

Criterios generales:

- **Dos períodos.** El *histórico* cubre todo el dataset y se usa para los totales. El *comparable* es 2011-2019, marcado con `periodo_parejo` en `dim_date`, y se usa para series, rankings y cobertura: fuera de ese rango el volumen por año no es comparable.
- **Moneda.** Los costos están en dólares estadounidenses (USD), según la documentación de Cost Data de Synthea (https://github-wiki-see.page/m/synthetichealth/synthea/wiki/Cost-Data).
- **Costo y cobertura.** El costo es `full_cost`. El porcentaje cubierto se calcula sobre `coverable_cost` (consulta y medicamentos), porque el dataset no registra cobertura de procedimientos. El costo de medicamentos es acumulado y se atribuye al encuentro en que empieza la receta.

Cada pestaña responde una pregunta de negocio. El detalle de tarjetas, valores de control y lectura está en `docs/analisis_dashboard.md`.

- **Pestaña 1 · KPIs Ejecutivos — ¿cuánto cuesta la atención, de qué se compone y cómo se concentra?** Costo total, costo por encuentro, pacientes, encuentros y % cubierto; composición del costo (dona); encuentros vs. costo por tipo de atención; concentración por decil.
- **Pestaña 2 · Operación y Tendencias (2011-2019) — ¿cómo evolucionan la actividad y el costo en el período comparable?** Costo anual por componente, encuentros por año, costo por encuentro por año y costo por paciente según tramo de edad.
- **Pestaña 3 · Clínico y Rankings (2011-2019) — ¿qué procedimientos, medicamentos, diagnósticos y organizaciones concentran costo o volumen?** Top 10 de cada categoría.
- **Pestaña 4 · Cobertura y Geografía (2011-2019) — ¿quién paga, cuánto queda sin cubrir y cómo se distribuye en el territorio?** % cubierto por aseguradora, monto no cubierto, costo por tipo de cobertura, mapa de pacientes por ciudad y costo por paciente por condado.
- **Pestaña 5 · Segmentación (bonus) — ¿qué perfiles de pacientes existen según uso y costo?** Pacientes vs. costo por segmento, composición del costo por segmento, encuentros agudos por segmento y detalle por segmento.

**Persistencia de Metabase.** Se probó bajar los contenedores con `docker compose down` (sin `-v`) y levantarlos de nuevo con `docker compose up -d`: el dashboard se conservó.

Capturas: `[completar: pegar capturas de cada pestaña]`

## Segmentación de pacientes (bonus)

El Notebook 02 aplica K-Means sobre una matriz por paciente. Se segmentó a los pacientes con k=4 a partir de nueve variables: cantidad de encuentros, costo total y cantidad de diagnósticos, procedimientos y medicamentos (las cinco en escala logarítmica), proporción de encuentros de emergencia e internación, edad y años de actividad. La silueta de k=4 es baja y la estructura es débil, más un continuo de utilización que grupos naturalmente separados; se elige k=4 por interpretabilidad. Es aprendizaje no supervisado y descriptivo: agrupa pacientes existentes, no predice.

Los cuatro segmentos se ordenan por costo medio y muestran una concentración marcada: el segmento de bajo costo reúne a la mayoría de los pacientes con una fracción menor del gasto, mientras que los segmentos intermedios explican la mayor parte del costo. El segmento de mayor costo medio es el más pequeño y concentra la mayor proporción de fallecidos y de encuentros agudos. Como el costo y los encuentros son acumulados sobre toda la historia de cada paciente, parte de la diferencia entre segmentos refleja los años de historia en el dataset y no solo el nivel de uso.

Los nombres de los segmentos se asignan por ranking de costo medio, así que son etiquetas ordinales. Los valores por segmento están en `docs/analisis_dashboard.md`, que además aclara por qué el decil superior (costo acumulado 2011-2019) y el segmento Alto costo (agrupamiento histórico por varias variables de uso) son medidas distintas. El resultado se persiste en `clean_data/patient_segments.csv` y en `analytics.patient_segments`.

## Limitaciones

- El dataset es sintético: los patrones y los costos no representan un sistema de salud real y no permiten extrapolar a una población real.
- El análisis es descriptivo: describe concentraciones y tendencias, pero no explica las causas del costo ni evalúa la eficiencia de organizaciones o prestadores.
- El costo baja hacia el final del período sin que este dataset permita determinar la causa, y el costo de medicamentos de los años recientes está subestimado porque `total_cost` acumula las dispensas y no incluye las posteriores al corte.
- La edad en `age_group` es el tramo del paciente al momento del encuentro, no su edad actual; un mismo paciente puede aparecer en más de un tramo.
- Algunos condados tienen pocos pacientes, por lo que su costo por paciente es inestable y no admite conclusiones.
- El porcentaje cubierto se calcula sobre consulta y medicamentos: el dataset no registra cobertura de procedimientos, así que no equivale a la parte que paga el paciente sobre el costo completo.

## d) Infraestructura y despliegue

En local el proyecto corre con Docker Compose (PostgreSQL 16, pgAdmin y Metabase) y los datos quedan en volúmenes; la prueba de persistencia de Metabase se describe en la sección c. El esquema `public` se aplica automáticamente al crear la base desde cero, porque el compose lo monta en el directorio de inicialización de PostgreSQL.

Herramientas locales y para qué se usó cada una:

- **Python** — lenguaje del pipeline y de los notebooks.
- **pandas** — limpieza, tipado y estandarización de los CSV.
- **SQLAlchemy** — conexión y carga de datos a PostgreSQL.
- **scikit-learn** — K-Means y métricas de la segmentación (Notebook 02).
- **PostgreSQL 16** — base con los esquemas `public` y `analytics`.
- **Docker Compose** — orquestación local de PostgreSQL, pgAdmin y Metabase.
- **pgAdmin** — administración de la base y verificación de las consultas de control.
- **Metabase** — dashboard y visualizaciones.
- **Git y GitHub** — control de versiones y publicación del repositorio.

### Despliegue en AWS

El despliegue se realizó en una instancia EC2 `t3.small` con Amazon Linux 2023 en la región `us-east-2`, con 8 GiB gp3 y 2 GB de swap. En la instancia corre el mismo Docker Compose que en local — PostgreSQL, pgAdmin y Metabase — con volúmenes persistentes para PostgreSQL y Metabase. La persistencia se verificó con `docker compose down` (sin `-v`) y `docker compose up -d`: los datos y el dashboard se conservaron.

Los datos se migraron con `pg_dump`, `scp` y `pg_restore`: 53.346 encuentros, 1.171 pacientes y 1.171 segmentos.

El Security Group deja abierto el puerto 4000 (Metabase); los puertos 22 (SSH) y 8080 (pgAdmin) están restringidos a la IP de administración, y el 5432 (PostgreSQL) queda cerrado. La cuenta se administra con un usuario IAM administrador con MFA y cuenta con una alerta de gasto cero en AWS Budgets. En Metabase se creó un usuario de consulta sin permiso para crear consultas. No se usaron S3 ni RDS: la base corre en el contenedor de PostgreSQL de la instancia.

## e) Reproducción y acceso

El orden de ejecución local está en `docs/sql_y_roles.md`. El flujo de datos hasta el acceso de los usuarios en AWS es:

```mermaid
flowchart LR
    CSV["CSV de Synthea"] --> NB["Notebooks 01 y 02"]
    NB --> PG[("PostgreSQL local<br/>public + analytics")]
    PG -->|"pg_dump → scp → pg_restore"| EC2["EC2 · Docker Compose<br/>(3 contenedores)"]
    EC2 --> PSQL[("PostgreSQL<br/>volumen persistente")]
    EC2 --> PGA["pgAdmin :8080"]
    EC2 --> MB["Metabase :4000<br/>volumen persistente"]
    MB -->|"puerto 4000"| USERS["Usuarios"]
```

## f) Conclusiones

Se cumplió el pipeline propuesto: limpieza y carga de las ocho tablas, modelo en estrella, dashboard de cinco pestañas y segmentación con K-Means, con conciliación entre `public` y `analytics` en cero. El despliegue se cerró en EC2 con Docker Compose y acceso a Metabase por el puerto 4000; no se usaron S3 ni RDS, y la migración se hizo con `pg_dump`, `scp` y `pg_restore`. Quedan como trabajo futuro HTTPS/dominio propio e IP elástica, además de las limitaciones ya documentadas.

El enlace de acceso y las credenciales se entregan en Academy y en Crew Control.
