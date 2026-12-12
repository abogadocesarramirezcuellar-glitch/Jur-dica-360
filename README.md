# Jurídica 360
Proyecto independiente de vigilancia judicial. Repositorio público: solo código, sin expedientes, datos de clientes, credenciales ni informes privados.

## Interfaz pública
URL prevista: https://abogadocesarramirezcuellar-glitch.github.io/Jur-dica-360/
En Settings > Pages, seleccione GitHub Actions para el flujo incluido; alternativamente Deploy from a branch, main, /(root). La URL se considera operativa únicamente después de verificar el despliegue.

## Agente y servidor privado
1. Instale Python 3.11+ en Windows y copie agente/ fuera del repositorio público. Copie config.example.json a config.json y configure carpeta local, archivo LISTADO DE PROCESOS JUDICIALES.xlsx, hoja, servidor HTTPS y token de escritura. El radicado debe ser texto de 23 dígitos; Excel numérico pierde precisión. No se modifica el original.
2. Aloje servidor/server.py detrás de HTTPS, con almacenamiento SQLite persistente privado (VJ_DB), VJ_READ_TOKEN y VJ_WRITE_TOKEN distintos de al menos 32 caracteres, VJ_ORIGIN=https://abogadocesarramirezcuellar-glitch.github.io y PORT. No publique la base ni tokens. Proteja el servidor, controle acceso y haga copias de seguridad. No se ha desplegado el servidor desde GitHub Pages, que solo sirve archivos estáticos.
3. En PowerShell ejecute agente/instalar.ps1. La tarea revisa Excel cada 15 minutos con el equipo encendido y sesión disponible. Consulta CPNU lunes, miércoles y viernes a partir de las 08:00 America/Bogota; para prueba inicial: .venv\Scripts\python.exe agent.py --consultar-ahora.
4. Abra el panel e introduzca URL HTTPS y token de lectura; no se guarda en almacenamiento del navegador. Se actualiza cada minuto durante la sesión. PDF mediante impresión privada.

## Alcance y límites
Rutas candidatas CPNU sin contrato API confirmado: validar antes de usar en producción. Ante 401/403/429 se detiene el corte de consultas. No eludir restricciones. Historial público recuperado = evidencia parcial, no verificación jurídica integral. No se calculan términos sin evidencia. Ausencia de fila Excel no implica terminación judicial. No se reemplaza inventario por un corte vacío. Revisión diaria de estados y notificaciones sigue siendo necesaria. No se han conectado el archivo real ni el servidor hasta configurar sus accesos.
