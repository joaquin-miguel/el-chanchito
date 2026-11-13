# Uso de prompt

Es un muy buen método: el brief es tu especificación, y cada prompt es un recorte de ella para una tarea concreta. Para que funcione bien:

Guardá el brief en el repo (docs/), así es la fuente de verdad y viaja con el código.
Cada prompt, una tarea de una fase: pegás solo la parte del brief que aplica (por ejemplo, el modelo de datos y la fila de cuotas para el esquema SQL), no el documento entero.
Estructura repetible para cada prompt:
Contexto: qué es el proyecto y en qué fase estás.
Tarea: una sola cosa concreta.
Restricciones: decisiones ya tomadas (por ejemplo, “uv, Postgres, Pydantic, tipado estático”).
Criterio de aceptación: cómo vas a saber que está bien (tests que deben pasar).
Actualizá el brief cuando cambie una decisión, para que los prompts nuevos no partan de información vieja.

---

[Pegar acá el bloque de contexto base de la guía]

Fase: 1


Tarea: armar un docker-compose.yml con PostgreSQL (imagen oficial,
versión fija), volumen con nombre, healthcheck, variables desde un .env,
un .env.example sin secretos y un script de inicialización que cree tres
roles: uno para la aplicación, uno para dbt y el administrador
reservado para mantenimiento.

Restricciones: el puerto de la base no se publica fuera de la máquina;
la aplicación nunca usa el usuario postgres; contraseñas solo desde el .env.

Criterio de aceptación: con un solo comando levanta, los datos sobreviven
a un reinicio y me conecto desde Python con uv usando el rol de la
aplicación, que no tiene permisos de superusuario.

Formato de respuesta: primero explicame el enfoque en pocas líneas,
después los archivos y al final cómo verificar cada criterio.

Antes de cada cambio me explicas qué vas a tocar y por qué, me preguntas si tengo dudas y lo corremos juntos.
Luego quiero que lo dejes escrito a modo de guia lo que se hizo en docs/estructura.
