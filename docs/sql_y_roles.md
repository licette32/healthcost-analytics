# Scripts SQL y roles

El orden de ejecución es: levantar los servicios con Docker, correr el notebook 01, correr el notebook 02, sincronizar la base en Metabase y recién entonces ejecutar `python metabase/crear_dashboard.py`. Si se vuelve a correr el notebook 01, hay que repetir el 02, resincronizar y reconstruir el dashboard.

## 01_schema_public.sql
Crea las 8 tablas del esquema `public` con sus claves primarias y foráneas e índices. Las tablas de datos se cargan desde el notebook 01. El compose lo monta en `docker-entrypoint-initdb.d`, así que al crear la base desde cero ya queda armado. Los índices por `encounter_id` evitan que el borrado de recarga recorra la tabla entera por cada encuentro.

## 02_schema_analytics.sql
Arma el modelo estrella en el esquema `analytics`: `fact_encounters` (una fila por encuentro), `fact_clinical_detail` (una fila por ítem clínico del encuentro) y las dimensiones fecha, paciente, proveedor, organización y pagador, más dos vistas de apoyo para Metabase. Lo ejecuta el notebook 01 después de cargar `public`.

El script empieza con `DROP SCHEMA analytics CASCADE`, de modo que el esquema `analytics` se recrea completo en cada corrida del notebook 01. En consecuencia, `patient_segments` vuelve a quedar vacía al recrear el esquema y se vuelve a llenar recién cuando corre el notebook 02.

El costo a usar en los análisis es `full_cost`: consulta más procedimientos más medicamentos. En este dataset `total_claim_cost` es igual al costo base del encuentro y no suma procedimientos ni medicación.

## patient_segments y el notebook 02
La tabla `analytics.patient_segments` la crea el script anterior, pero queda sin filas hasta que corre el notebook 02, que es quien calcula los segmentos y los persiste. Por eso el orden importa: primero el notebook 01, después el 02, luego la sincronización de Metabase y por último la reconstrucción del dashboard. Si se vuelve a correr el notebook 01, hay que repetir el 02, resincronizar y reconstruir el dashboard.

Las tarjetas del bonus de segmentación dependen de esa carga: sin el paso del notebook 02, la tabla existe pero está vacía y esas tarjetas no muestran datos.

## crear_dashboard.py (Metabase)
El dashboard se arma con `metabase/crear_dashboard.py` a través de la API de Metabase: cinco pestañas, 25 tarjetas con SQL nativo y cuatro filtros globales (Año, Tipo de atención, Aseguradora y Género). Como el dashboard vive en el volumen de Metabase, el script lo reconstruye; por eso se ejecuta al final, después de sincronizar la base.

## consultas_dashboard.sql (control)
`metabase/consultas_dashboard.sql` reúne las consultas de control sin filtros, para verificar los valores en pgAdmin. No son las que se cargan en el dashboard; eso lo hace el script. Los valores de control con los que se verificó cada tarjeta están en `docs/analisis_dashboard.md`.

## 03_roles.sql (opcional)
No hace falta para que el proyecto funcione. Agrega dos cosas:
- El esquema `etl`, con una tabla de auditoría de cargas (`audit_log`) y otra con los resultados de los chequeos de calidad (`dq_results`).
- Dos roles con mínimo privilegio: `etl_user`, que escribe en `public`, `analytics` y `etl`, y `bi_user`, que solo lee `public` y `analytics`. La idea es que Metabase se conecte con `bi_user` y no con el usuario administrador.

Se ejecuta con `psql`, pasando las contraseñas por variable (nunca escritas en el archivo):

    psql -v ON_ERROR_STOP=1 -v etl_password="$ETL_USER_PASSWORD" -v bi_password="$BI_USER_PASSWORD" -f sql/03_roles.sql

Si no se corre, el notebook avisa que no pudo iniciar la auditoría y sigue sin ella. Este script es opcional y no está probado en el entorno del proyecto; se conserva como una mejora y no debe darse por aplicado.
