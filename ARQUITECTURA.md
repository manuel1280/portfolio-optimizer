# Arquitectura para producción

La idea central es que el cliente no suba archivos. Elige su nivel de riesgo en la app de Fintual y el servicio usa retornos que Fintual ya validó. La carga de CSV queda como herramienta interna del equipo de Inversiones.

## Componentes

1. **Frontend:** una pantalla en React dentro de la app actual, con la composición, el riesgo y el retorno del portafolio. Habla con el backend de Fintual, que ya maneja la sesión del cliente, y este llama al optimizador por red privada.
2. **API de optimización:** este mismo servicio FastAPI en Docker, sobre AWS ECS Fargate detrás de un balanceador interno. No guarda estado, así que escala agregando contenedores según el uso de CPU.
3. **Datos:** un proceso diario, programado con EventBridge, trae los retornos, los valida (faltantes, saltos anormales, dividendos) y los guarda en PostgreSQL (RDS). El archivo original queda en S3.
4. **Resultados:** cada portafolio se guarda con la versión del código, la de los datos y sus parámetros. Así se puede explicar después qué se le mostró a cada cliente y por qué.
5. **Precálculo:** si los niveles de riesgo son pocos, el mismo proceso diario calcula esos portafolios. Los clientes leen un resultado guardado y el optimizador solo corre para casos a medida.

## Despliegue y operación

- **CI/CD:** GitHub Actions corre linter y pruebas, construye la imagen y la publica en ECR. ECS la despliega de forma gradual y vuelve a la versión anterior si falla el chequeo de salud.
- **Infraestructura:** Terraform, con ambientes separados de pruebas y producción.
- **Monitoreo:** CloudWatch para latencia, errores y CPU, y Sentry para excepciones. Agregaría alertas del negocio: datos del día sin llegar, solicitudes sin solución y cambios bruscos de pesos entre un día y otro.
- **Seguridad:** servicio sin acceso público, secretos en Secrets Manager, permisos mínimos y límites de tamaño, tiempo y frecuencia.
- **Cambios al modelo:** una versión nueva corre en paralelo, sin mostrarse a clientes, y el equipo de Inversiones compara los resultados antes de aprobarla.

## Decisiones

- **API síncrona, sin cola.** Resolver el ejemplo toma unos 10 ms, y 100 activos con 10 años de datos, 0,3 s. Agregaría SQS y workers si aparecen cálculos de varios segundos, como backtests o simulaciones.
- **Fargate y no Kubernetes.** Es un solo servicio sin estado. Kubernetes se justifica si Fintual ya lo opera o si hay muchos servicios que coordinar.
- **PostgreSQL y no una base especializada.** Son pocos activos y un dato por día; cabe de sobra y facilita la auditoría.
- **Servicio separado del backend principal.** Las librerías numéricas y el uso de CPU son distintos, y el equipo de Inversiones puede publicar cambios sin tocar el resto.

Empezaría con la API, los datos diarios y el monitoreo. El precálculo y la cola los agregaría cuando el uso los pida.
