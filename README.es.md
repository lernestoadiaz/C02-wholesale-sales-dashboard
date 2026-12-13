# Dashboard de ventas mayoristas: Power BI + Looker Studio sobre 7.7 millones de líneas de factura

[English](README.md) · **Español**

> Un dashboard interactivo de ventas para un distribuidor mayorista de licores, construido con 7.7 millones de líneas de factura públicas. Un pipeline reproducible en Python/SQL alimenta un modelo estrella en Power BI y una versión pública en Looker Studio, y cada KPI está reconciliado contra SQL: 4,950 comprobaciones, cero fallas.

![Página Executive Overview en Power BI](assets/01_executive_overview.png)

*Proyecto de portafolio — escenario basado en datos públicos.*

## El problema
El equipo comercial de un distribuidor mayorista de licores que vende a unas 2,200 tiendas pidió "un dashboard interactivo con los KPIs del negocio, que se actualice a partir de mis datos y que mi equipo pueda explorar sin ayuda". El director necesita una página ejecutiva; los gerentes de categoría y de cuentas necesitan saber qué productos, clientes y regiones explican el crecimiento o la caída. Los datos publicados lo complican: cambian de grano a mitad de 2025, repiten filas completas y traen cifras que no se pueden sumar tal como llegan. El equipo necesita números confiables, comparaciones contra el año y el mes anteriores, y un proceso que pueda repetir.

Preguntas que responde el dashboard:

| | Pregunta | Página |
|---|---|---|
| BQ1 | ¿Cómo evolucionan las ventas netas y los litros contra el año anterior, el mes anterior y el acumulado del año? | Executive Overview |
| BQ2 | ¿Qué categorías, proveedores y productos impulsan o frenan el crecimiento? ¿Se mueve el precio por litro? | Products and Mix |
| BQ3 | ¿Qué tan concentradas están las ventas por tienda, cadena y condado? ¿Cuántas tiendas están activas, son nuevas o se perdieron? | Customers and Regions |
| BQ4 | ¿Cuál es la tasa de devoluciones y dónde se concentra? | Customers and Regions, Products and Mix |
| BQ5 | ¿Qué se corrigió en los datos y cuánto cambia el resultado? | Data Quality |

## El resultado
- **Un reporte de Power BI de 7 páginas** (vista ejecutiva, productos, clientes, detalle de tienda y de producto, calidad de datos, página de tooltip) sobre un modelo estrella con 73 medidas DAX, inteligencia de tiempo (YoY, MoM, acumulado del año y acumulado vs año anterior) e interactividad avanzada: drill-through, tooltip de página, marcadores de reinicio y filtros sincronizados.
- **Una versión pública en Looker Studio** con los KPIs principales, sin iniciar sesión: [abrir el reporte](https://datastudio.google.com/reporting/26ba5834-7463-4fd9-92c5-b841ce4e52e8).
- **Un solo comando reconstruye todo**: 8,275,221 filas publicadas → 7,721,145 filas del modelo, 7 tablas del modelo y 4 extractos para Looker en uno o dos minutos.
- **Cada KPI reconciliado contra SQL**: 4,950 comprobaciones en cinco capas, todas aprobadas. Power BI coincide con SQL al centavo en 1,584 combinaciones de mes × familia, y el reporte público de Looker coincide con Power BI en 15 valores principales.
- **Un catálogo de KPIs** con 18 KPIs base, 4 patrones de inteligencia de tiempo y 4 KPIs de calidad de datos, cada uno con definición de negocio, fórmula DAX y equivalente SQL ([catálogo](reports/kpi_catalog.md)).

### Interacciones
Drill-through de una fila de tienda a su propia página, y tooltip de página sobre la tendencia mensual:

![Drill-through de la tabla Stores a Store Detail](assets/07_drillthrough_store_detail.gif)

![Tooltip de página sobre las ventas netas mensuales](assets/08_tooltip_month.gif)

## Hallazgos principales (2025 vs 2024)
1. **Las ventas cayeron 5.0 % y es un tema de volumen.** Las ventas netas pasaron de $447.2 M a $424.8 M (−$22.4 M). Los litros bajaron 4.8 %, mientras que el precio por litro se mantuvo en $19.15 (−0.2 %), así que no hay señal de que los clientes compren productos más baratos.
2. **Los dos proveedores más grandes se movieron en sentidos opuestos.** Diageo Americas (20.3 % de las ventas netas) cayó 8.8 %, mientras que Sazerac (17.7 %) creció 7.8 %. Los 20 mayores proveedores suman 90.9 % de las ventas, así que pocas cuentas explican la mayor parte del movimiento.
3. **Más tiendas, compras más chicas.** Las tiendas activas subieron 3.8 % (2,161 → 2,243): 191 tiendas nuevas aportaron $8.4 M y las 109 tiendas perdidas habían comprado $4.9 M el año anterior. Aun así, las ventas netas por tienda activa bajaron de $207 K a $189 K (−8.5 %).
4. **Las ventas dependen de pocas tiendas.** El 10 % superior de las tiendas genera 59.1 % de las ventas netas (58.1 % en 2024); las cadenas suman 61.2 % de las ventas, y Hy-Vee solo concentra 30.3 %.
5. **Los datos crudos habrían engañado a quien los usara tal como llegan.** Entre septiembre y diciembre de 2025 aparecen 554,076 filas duplicadas (unos $95.9 M, 6.7 % de las filas publicadas); sin quitarlas, el cuarto trimestre de 2025 se vería aproximadamente el doble de grande. La página Data Quality muestra qué se corrigió y cuánto.

![Página Customers and Regions](assets/03_customers_and_regions.png)

## Por qué no se muestra el margen bruto
Se consideró y se dejó fuera a propósito, con evidencia ([decisión D-C02-07](reports/kpi_catalog.md#deliberately-excluded-gross-margin)):

1. **No hay comparación contra el año anterior.** La fuente publica el costo estatal por botella solo desde julio de 2025; de enero de 2023 a junio de 2025 no hay costo.
2. **Está regulado, no se gestiona.** El Código de Iowa §123.24 fija el precio como costo mayorista más un margen de hasta 50 %. El margen observado es de ~33.3 % constante (julio–octubre de 2025: 33.2–33.5 %), así que no explicaría el desempeño ni apoyaría decisiones.
3. **Mandaría una señal falsa.** En noviembre–diciembre de 2025 las ventas superan botellas × precio de lista (probablemente por cargos adicionales como el de caja dividida), lo que se vería como una "mejora de margen" falsa de +2.6 puntos porcentuales.
4. **Estimarlo se probó y se descartó.** Una estimación de margen por producto, probada hacia atrás en octubre–diciembre de 2025, tuvo cerca de 0.2 pp de error en un mes normal y 1.8 pp por categoría, pero solo repite la regla regulatoria.

---

## Datos
| | |
|---|---|
| Fuente | [Iowa Liquor Sales](https://data.iowa.gov/d/m3tr-qhgy) — Departamento de Ingresos de Iowa, Oficina de Operaciones de Alcohol (data.iowa.gov) |
| Licencia | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| Periodo / descarga | Enero de 2023 – diciembre de 2025 (3 años completos), descargado el 2026-12-09 |
| Tamaño | 8,275,221 filas publicadas · 1.76 GB en 3 archivos zip anuales · 7,721,145 filas tras quitar duplicados exactos |

Los archivos originales superan por mucho lo que GitHub permite, por eso no están en el repositorio. Descarga los tres archivos anuales (`iowa_liquor_sales_2023_1260_rows.zip`, `..._2024_1261_...`, `..._2025_1262_...`) de data.iowa.gov a `data/raw/2026-12_iowa-liquor-sales/`. En `data/sample/` hay una muestra: un mes completo (diciembre de 2025) de la tabla de hechos y las filas de dimensiones que usa.

Los datos son públicos y se transformaron para este proyecto (deduplicación, litros recalculados, clasificación de cadenas); no son un producto oficial del Estado de Iowa. Escenario: un equipo ficticio de un distribuidor construido con datos públicos; no se representa a ninguna empresa ni cliente real.

## Proceso
1. **Diagnóstico** — perfilado de la fuente con SQL ([notebook](notebooks/01_profile_iowa.ipynb)): 11 hallazgos, entre ellos filas duplicadas, un cambio de grano de factura en septiembre de 2025, litros redondeados a enteros en noviembre–diciembre de 2025, 9,061 líneas de devolución y campos de costo vacíos antes de julio de 2025.
2. **Diseño** — escenario, audiencia y preguntas de negocio; catálogo de KPIs; modelo estrella (una tabla de hechos y cinco dimensiones, incluido el calendario) con 14 reglas de preparación documentadas ([modelo de datos](reports/data_model.md)); bocetos de páginas e interacciones ([diseño del dashboard](reports/dashboard_design.md)).
3. **Construcción** — un solo comando corre el pipeline: DuckDB para la carga, la deduplicación y el modelo estrella sobre millones de filas, pandas para la limpieza fina, salidas en Parquet y extractos agregados en CSV para Looker Studio. El modelo y el reporte de Power BI se versionan como proyecto (`.pbip`) con medidas en TMDL.
4. **Validación** — KPIs recalculados de forma independiente en SQL y comparados con Power BI y Looker en cinco capas ([reporte de reconciliación](reports/kpi_reconciliation.md)); una reconstrucción desde cero en una copia limpia da tablas con el mismo contenido; cada visual de Power BI tarda menos de 0.4 s en Performance Analyzer (la más lenta: 377 ms contra un límite de 2 s); criterios de aceptación revisados uno por uno ([verificación de aceptación](reports/acceptance_check.md)).

## Las dos versiones
| | Power BI | Looker Studio |
|---|---|---|
| Páginas | 7 (con drill-through y tooltip) | 3: Overview, Products, Customers and Regions |
| Datos | Modelo estrella completo, 7.7 M de filas de hechos | Extractos agregados (mes × condado × cadena × familia, y otros) para respetar los límites de la herramienta |
| Acceso | `.pbix` en el [Release de GitHub](https://github.com/lernestoadiaz/C02-wholesale-sales-dashboard/releases/tag/v1.0.0) (no hay enlace público gratuito) | [Enlace público](https://datastudio.google.com/reporting/26ba5834-7463-4fd9-92c5-b841ce4e52e8), sin iniciar sesión |

Looker Studio muestra números compactos por diseño (por ejemplo $424.8M) y da formato a números y fechas según la configuración regional de quien lo ve. Siete de los 15 valores principales coinciden con Power BI dentro de ese redondeo de pantalla y no al 0.01 %; los extractos de origen coinciden exactamente con SQL.

| Products and Mix (Power BI) | Overview (Looker Studio) |
|---|---|
| ![Products and Mix](assets/02_products_and_mix.png) | ![Overview de Looker Studio](assets/09_looker_overview.png) |

Hay más capturas en [`assets/`](assets/): Store Detail, Data Quality y las demás páginas de Looker Studio.

## Herramientas
Python · DuckDB (SQL) · pandas · PyArrow (Parquet) · Power BI (DAX, TMDL, `.pbip`) · Looker Studio · Jupyter

## Estructura del proyecto
```
data/
  raw/         archivos zip originales (nunca se modifican; no están en el repo)
  processed/   tablas del modelo (Parquet) y extractos para Looker (CSV)
  sample/      un mes de la tabla de hechos + dimensiones, en CSV
notebooks/     perfilado de la fuente
src/           carga, construcción del modelo, valores de referencia SQL, reconciliación
  reference/   reglas de cadenas y mapa de categorías a familias
powerbi/       modelo semántico (TMDL), proyecto del reporte (.pbip), tema
looker/        guía de construcción de Looker Studio
reports/       catálogo de KPIs, modelo de datos, diseño, reconciliación, verificación de aceptación
assets/        capturas y GIF
```

## Cómo ejecutarlo
```bash
git clone https://github.com/lernestoadiaz/C02-wholesale-sales-dashboard.git
cd C02-wholesale-sales-dashboard
python -m venv .venv
# Windows: .venv\Scripts\activate   ·   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# coloca los 3 archivos zip anuales en data/raw/2026-12_iowa-liquor-sales/
python src/check_env.py              # revisa Python, paquetes y archivos originales
python src/build_model.py            # carga los zip, construye el modelo y los extractos de Looker (1-2 min aprox.)
python src/kpi_reference.py          # valores de referencia SQL de cada punto de control de KPI
python src/reconcile_kpis.py compare # reporte de reconciliación (corre las capas que tienen su entrada; las capas de Power BI necesitan las exportaciones descritas en el encabezado del script)
```
Salidas: `data/processed/model/*.parquet` y `data/processed/looker/*.csv`. Usa `python src/build_model.py --restage` para reconstruir la carga desde los zip. Requiere Python 3.12 o superior.

**Power BI:** abre `powerbi/wholesale_sales_dashboard.pbip` en Power BI Desktop y ajusta el parámetro `DataFolder` (*Transformar datos > Editar parámetros*) a la ruta absoluta de `data/processed/model`. Para reconstruir el modelo desde los scripts TMDL, sigue [`powerbi/README.md`](powerbi/README.md). También puedes descargar `wholesale_sales_dashboard.pbix` del Release de GitHub.

## Licencia
Código: [MIT](LICENSE). Datos: consulta la licencia de la fuente en [Datos](#datos); los datos derivados conservan esos términos.

## Acerca de
Luis Acosta — Data & BI Analyst.
