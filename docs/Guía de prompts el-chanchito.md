# Guía de prompts: el-chanchito

Joaquín Miguel · Octubre 2026 · Complemento del brief del proyecto

## 1. Cómo usar esta guía

El brief es la especificación; cada prompt es un recorte de esa especificación para una tarea concreta. Reglas simples:

- Un prompt, una tarea. Si el pedido necesita dos verbos distintos, son dos prompts.
- Pegá siempre el bloque de contexto base (sección 3) y, además, solo la parte del brief que aplica a la tarea.
- Pedí siempre un criterio de aceptación verificable (tests que deben pasar, un comando que debe funcionar).
- Leé y entendé todo antes de aceptarlo. La lógica central la escribís vos y usás la IA como tutora.
- Nunca pegues secretos (`.env`, tokens) ni datos financieros reales: usá datos sintéticos.
- Si cambia una decisión, actualizá primero el brief y después el bloque de contexto base.

## 2. Plantilla reutilizable

**Contexto:** \[pegar el bloque de contexto base y, si hace falta, la sección del brief que aplica\]

**Fase:** \[1, 2 o 3\]

**Tarea:** \[una sola cosa concreta\]

**Restricciones:** \[decisiones ya tomadas que no se discuten, por ejemplo: uv, Postgres, Pydantic, tipado estático, código modular\]

**Criterio de aceptación:** \[cómo voy a saber que está bien: tests que pasan, comando que funciona\]

**Formato de respuesta:** \[por ejemplo: primero explicá el enfoque en pocas líneas, después el código, después los tests\]

## 3. Bloque de contexto base (pegar siempre)

Estoy desarrollando "el-chanchito", una app personal de finanzas (una sola persona por instancia, self-hosted con Docker Compose). Stack: Python 3.12 con uv, FastAPI como API, Streamlit como interfaz (páginas Hoy y Análisis), PostgreSQL con SQLAlchemy 2.0 síncrono (psycopg 3) y Alembic, dbt-postgres, Pydantic, pytest, ruff y mypy; bot de Telegram en la Fase 2. Modelo de datos: ingresos, gastos\_fijos (con vigencias: cada cambio de monto es una fila nueva con vigente\_desde), gastos\_variables, compras\_cuotas (monto\_total, cant\_cuotas, mes\_primera\_cuota como mes de impacto en el resumen de la tarjeta, tasa\_interes\_pct como recargo total sobre el monto, monto\_cuota\_real opcional), inversiones, y las tablas configuracion y cotizaciones. El número de cuota se calcula, nunca se guarda. No se registra el medio de pago. Quiero código limpio y modular, con tipado estático y tests, montos con Decimal (nunca float), funciones pequeñas de una sola responsabilidad, lógica de negocio separada de la API y la interfaz, commits con Conventional Commits y código, commits y docstrings en inglés (la interfaz y la documentación van en español); secretos en `.env` y preferencias en la tabla configuracion.

## 4. Prompts por fase

### Fase 1: MVP local

**1. Esquema y migración inicial con Alembic.** "Tarea: configurar Alembic y escribir la migración inicial que crea las cinco tablas del modelo de datos más configuracion, con claves primarias generadas por la base, claves foráneas a una tabla categorias, restricciones (montos positivos, cant\_cuotas mayor que cero, vigente\_hasta posterior a vigente\_desde) e índices por fecha. Criterio: la migración se aplica sobre un Postgres vacío sin errores, puedo deshacerla y volver a aplicarla, y un solo comando reconstruye todo el esquema desde cero. Explicá cada restricción en una línea."

**2. docker-compose con PostgreSQL.** "Tarea: armar un docker-compose.yml con Postgres (imagen oficial, versión fija), volumen con nombre para que los datos persistan, healthcheck, variables tomadas de un .env, un .env.example sin secretos y un script de inicialización (carpeta docker-entrypoint-initdb.d) que cree los roles de mínimo privilegio: uno para la aplicación, uno para dbt y el administrador reservado para mantenimiento. Criterio: con un solo comando levanta, los datos sobreviven a un reinicio y puedo conectarme desde Python con uv usando el rol de la aplicación, que no tiene permisos de superusuario."

**3. Cálculo de cuotas (modo tutor).** "Tarea: yo escribo la función que, dada una compra en cuotas y un mes, devuelve el número de cuota y el monto (con recargo total o monto real informado). No me des la solución. Primero listame los casos borde que debería testear; después revisá mi implementación y marcá errores y mejoras. Criterio: tests en pytest para sin interés, con interés, cambio de año, cuota finalizada, mes anterior al inicio y redondeo a centavos (la suma de las cuotas debe dar exactamente el total, asignando la diferencia a la última cuota)."

**4. Capa de servicio.** "Tarea: diseñar la función registrar\_gasto y sus equivalentes para ingresos y compras en cuotas, con modelos Pydantic de entrada y acceso a datos con repositorios de SQLAlchemy 2.0, separado de la lógica. Criterio: la validación vive en un solo lugar, hay tests con una base de pruebas y ningún endpoint ni cliente contiene reglas de negocio."

**5. API con FastAPI.** "Tarea: crear los endpoints para registrar un gasto, un ingreso y una compra en cuotas, y para consultar el resumen del mes (ingresos, fijos, variables, cuotas del mes, sobrante). Criterio: respuestas con modelos Pydantic, códigos de error claros, documentación automática funcionando y tests con TestClient."

**5b. Autenticación con token (modo tutor).** "Tarea: yo escribo la autenticación de la API con un token enviado como Bearer, validado desde una única dependencia de FastAPI aplicada a todos los endpoints, con el token leído del .env. No me des la solución: primero explicame cómo funciona el flujo y qué errores comunes debo evitar (token en el repo, comparación insegura, falta de HTTPS fuera de localhost); después revisá mi implementación. Criterio: tests que verifiquen que sin token responde 401, con token incorrecto responde 401 y con token correcto responde 200, y toda la lógica de autenticación vive en un solo lugar."

**6. Página Hoy en Streamlit.** "Tarea: construir la página Hoy con un formulario mínimo (monto y categoría; fecha de hoy por defecto; concepto opcional) y, al guardar, indicadores en vivo del mes: ingresos, gastos, cuotas, cuánto sobra y porcentaje usado. Criterio: guardar un gasto actualiza los indicadores sin recargar a mano, la app solo habla con la API y los errores de validación se muestran de forma clara."

**7. Modelos dbt de staging.** "Tarea: crear los modelos staging de cada tabla (nombres consistentes, tipos correctos) y el seed de categorias. Criterio: dbt build corre sobre Postgres, con tests not\_null, unique y accepted\_values en los campos clave."

**8. Modelo dbt del cronograma de cuotas.** "Tarea: crear un modelo intermediate que genere una fila por cuota futura de cada compra, con número de cuota, mes y monto (considerando recargo o monto real), y uno que expanda los gastos fijos por mes según sus vigencias. Criterio: un test propio verifica que la suma de las cuotas de cada compra iguala su monto total más el recargo."

**9. Marts.** "Tarea: crear los marts de movimientos mensuales unificados, capacidad de ahorro (ingresos menos egresos) y cuotas comprometidas por mes. Criterio: los números coinciden con un cálculo manual sobre datos de ejemplo y la documentación de dbt describe cada columna."

### Fase 2: estándar profesional

**10. Página Análisis.** "Tarea: construir la página Análisis en Streamlit con Plotly, leyendo los marts: gasto por categoría, evolución del ahorro mes a mes, cuotas comprometidas a futuro y ahorro en USD. Criterio: cada gráfico responde una pregunta concreta (escribila como título) y la página carga rápido."

**11. Bot de Telegram.** "Tarea: implementar el parser de mensajes con la sintaxis acordada (monto y categoría obligatorios, concepto opcional, + para ingresos, 6c para cuotas, 6c 20% con interés, /saldo), atajos de categoría desde una tabla, botones cuando falta la categoría y una confirmación de una línea con lo que queda del mes. Criterio: el parser tiene tests unitarios independientes de Telegram, el bot solo acepta mi chat ID y llama a la misma API que Streamlit."

**12. Cotizaciones por API.** "Tarea: integrar DolarAPI con un caché de pocos minutos, guardar cada consulta en la tabla cotizaciones y usar la última guardada si la API falla; la cotización de referencia se lee de configuracion (MEP por defecto). Criterio: tests con la API simulada para éxito, caída y respuesta inválida."

**13. Módulo de viajes.** "Tarea: diseñar las tablas viajes y viaje\_items (categoría, monto, moneda, estado: estimado, reservado o pagado), la conversión a pesos con las cotizaciones y el cálculo de cuánto ahorrar por mes para llegar al costo estimado según la capacidad de ahorro. Criterio: modelo separado del gasto personal, con tests del cálculo mensual."

**14. Calidad e integración continua.** "Tarea: configurar ruff, mypy, pytest y pre-commit, y un workflow de GitHub Actions que los corra en cada push. Criterio: el workflow falla si hay errores de lint, tipos o tests, y el README muestra el estado."

### Fase 3: operación y robustez

**15. Dockerfiles y compose completo.** "Tarea: escribir los Dockerfile de la API y de la app Streamlit usando uv (build en varias etapas, usuario sin privilegios, .dockerignore) y un compose con db, api, app y bot. Criterio: en una carpeta limpia, con solo clonar y completar el .env, docker compose up deja todo funcionando con datos de ejemplo."

**16. Backups, roles de la base y alertas.** "Tarea: explicarme paso a paso, con comandos y sin dar nada por sabido, cómo \[crear el script de inicialización con los roles de mínimo privilegio / armar el servicio de backups con retención de 7 respaldos / enviar alertas por Telegram cuando algo falla\], con la seguridad como prioridad. Criterio: al final puedo verificar el resultado, probar una restauración o una falla simulada, y entiendo qué protege cada medida."

## 5. Prompts transversales

**Revisión de código.** "Revisá este diff contra el brief. Marcá bugs, casos borde sin test, violaciones de las decisiones ya tomadas y partes difíciles de leer. No reescribas todo: priorizá los cinco problemas más importantes."

**Depuración.** "Tengo este error: \[traza\]. Contexto: \[qué intentaba hacer y qué cambié\]. Explicame la causa probable, cómo confirmarla y recién después la corrección."

**Aprender un concepto.** "Explicame \[concepto\] con un ejemplo mínimo de este proyecto. Después hacéme tres preguntas para comprobar que lo entendí."

**Preparar la entrevista.** "Actuá como entrevistador técnico. Preguntame sobre las decisiones de el-chanchito (cuotas, idempotencia, separación de base operativa y analítica, dbt) y evaluá mis respuestas con honestidad."

**README.** "Ayudame a redactar el README de el-chanchito: el problema en dos líneas, un diagrama de arquitectura, cómo correrlo en tres comandos con datos de ejemplo y una sección de decisiones técnicas. Pedime lo que te falte en lugar de inventarlo."
