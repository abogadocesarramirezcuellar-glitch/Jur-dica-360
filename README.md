# Jurídica 360
Proyecto independiente de vigilancia judicial. Repositorio público: solo código, sin expedientes, datos de clientes, credenciales ni informes privados.

## Interfaz pública
URL prevista: https://abogadocesarramirezcuellar-glitch.github.io/Jur-dica-360/
En Settings > Pages, seleccione GitHub Actions para el flujo incluido; alternativamente Deploy from a branch, main, /(root). La URL se considera operativa únicamente después de verificar el despliegue.

## Agente y servidor privado
1. Instale Python 3.11+ en Windows y copie agente/ fuera del repositorio público. Copie config.example.json a config.json y configure carpeta local, archivo LISTADO DE PROCESOS JUDICIALES.xlsx, hoja, servidor HTTPS y token de escritura. El radicado debe ser texto de 23 dígitos; Excel numérico pierde precisión. No se modifica el original.
2. Aloje servidor/server.py detrás de HTTPS, con almacenamiento SQLite persistente privado (VJ_DB), VJ_WRITE_TOKEN de al menos 32 caracteres, VJ_GOOGLE_CLIENT_ID y VJ_ALLOWED_EMAIL (único Gmail autorizado, ambos configurados en el servidor), VJ_ORIGIN=https://abogadocesarramirezcuellar-glitch.github.io y PORT. No publique la base ni tokens. Proteja el servidor, controle acceso y haga copias de seguridad. No se ha desplegado el servidor desde GitHub Pages, que solo sirve archivos estáticos.
3. En PowerShell ejecute agente/instalar.ps1. La tarea revisa Excel cada 15 minutos con el equipo encendido y sesión disponible. Consulta CPNU lunes, miércoles y viernes a partir de las 08:00 America/Bogota; para prueba inicial: .venv\Scripts\python.exe agent.py --consultar-ahora.
4. Configure el acceso Google descrito abajo. Abra el panel e inicie sesión con el Gmail autorizado; la credencial solo permanece en memoria. Se actualiza cada minuto durante la sesión. PDF mediante impresión privada.

## Alcance y límites
Rutas candidatas CPNU sin contrato API confirmado: validar antes de usar en producción. Ante 401/403/429 se detiene el corte de consultas. No eludir restricciones. Historial público recuperado = evidencia parcial, no verificación jurídica integral. No se calculan términos sin evidencia. Ausencia de fila Excel no implica terminación judicial. No se reemplaza inventario por un corte vacío. Revisión diaria de estados y notificaciones sigue siendo necesaria. No se han conectado el archivo real ni el servidor hasta configurar sus accesos.

## Acceso privado con Google (v3.1)
- Google Cloud Console > Google Auth Platform: configure la pantalla de consentimiento (tipo externo, usuario de prueba si aplica), y cree un cliente OAuth de tipo aplicación web. Origen JavaScript autorizado: `https://abogadocesarramirezcuellar-glitch.github.io` (sin ruta). Solo se requiere identidad básica; no se solicitan permisos de Gmail o Drive. No se requiere client secret en el navegador.
- Instale `pip install -r servidor/requirements.txt` en el servidor. Configure `VJ_GOOGLE_CLIENT_ID` con el ID de cliente web, `VJ_ALLOWED_EMAIL` con el Gmail autorizado, y las variables privadas de despliegue anteriores. No publique el correo autorizado, token ni base en el repositorio.
- En GitHub Settings > Secrets and variables > Actions > Variables, defina `VJ_API_URL` como el origen HTTPS del servidor privado (sin ruta). Ejecute el workflow Publicar Jurídica 360 desde Actions o haga un commit. El valor público se incluye en auth-config.json.
- El acceso queda bloqueado hasta que el servidor valide la firma, audiencia, emisor, caducidad y correo verificado del token Google. El token de escritura del agente sigue siendo independiente y no concede lectura. Cerrar sesión borra datos y credenciales del navegador; la sesión caduca al vencer el token. No se almacena contraseña Google. La autenticación no concede acceso a Gmail ni activa por sí sola el agente Excel o el correo programado.
- Sin backend OAuth operativo el portal muestra el estado de instalación y no permite acceso al panel. No existe usuario de prueba ni modo de omitir la autenticación.

## Acceso alternativo (v3.2)
El servidor puede habilitar acceso con correo autorizado y una clave aleatoria del aplicativo mediante VJ_ACCESS_SHA256 y VJ_SESSION_SECRET (secretos privados en Render). No es OAuth ni usa la contraseña de Gmail. El servidor emite sesiones firmadas de hasta una hora; rotar las dos variables invalida las claves/sesiones anteriores. Sin base persistente el portal permite autenticarse y usar Excel local, pero no acepta sincronización. No utilizar almacenamiento efímero para expedientes. URL de API: https://juridica-360-api.onrender.com.

## Dos fuentes independientes (v4.2)
Integraciones permite seleccionar LISTADO DE PROCESOS.xlsx (o LISTADO DE PROCESOS JUDICIALES.xlsx) y LISTADO DE LIQUIDACIONES PATRIMONIALES.xlsx. Se conservan las fichas de ambos listados y se cuentan los radicados únicos una sola vez. Los expedientes sin radicado válido permanecen en revisión local. Si se elige vigilancia, el navegador lee cada 60 segundos mientras la sesión y pestaña estén abiertas; no guarda los archivos al cerrar sesión. Consultar el servidor sin corte no borra el inventario local. El agente Windows acepta el arreglo archivos de config.example.json y lee ambos cada 15 minutos cuando está instalado. Requiere acceso a ambos libros, almacenamiento persistente y token privado configurado; no se ha activado automáticamente por publicar el sitio. El reporte de correo es una automatización separada.

## Precarga privada (v4.4)
El servidor lee las dos copias binarias desde variables privadas VJ_BOOK_PROCESOS y VJ_BOOK_LIQUIDACIONES. `/api/books` exige el mismo token Google verificado que `/api/snapshot`. El repositorio y GitHub Pages solo contienen código, no los libros. Las copias se pueden actualizar desde Drive por el operador autorizado. La copia local seleccionada prevalece durante la sesión. La variable privada VJ_CUT_JSON permite mostrar un corte judicial independiente cuando todavía no hay base conectada; no sustituye el histórico persistente. No incluir datos en logs o repositorio. Base gratuita Render caduca a los 30 días; no es almacenamiento definitivo.

## Conexión PostgreSQL
El módulo pgstore.py registra de manera idempotente los cortes privados autorizados de VJ_CUT_JSON en PostgreSQL cuando existe VJ_DATABASE_URL. La configuración render-db.yaml referencia la base existente sin exponer su contraseña. Aplicar solamente tras revisar y aprobar el plan de adopción del servicio existente. La base gratuita caduca el 12/01/2027; conservar respaldo en Drive y definir persistencia posterior. Si la conexión falla se mantiene la lectura de la copia privada de Render, pero no se declara persistencia SQL verificada.

## V4.7 importación revisada
Las fichas repetidas de un mismo ITEM consecutivo se agrupan únicamente cuando coinciden número original, despacho, clase y al menos una parte. Las coincidencias exactas de radicado de 23 dígitos conservan las partes y fichas de todas las filas; los despachos divergentes se señalan. Un número Excel redondeado se muestra como valor original, sin usarlo como identificador judicial exacto. Se separa identificación del radicado de verificación de actuaciones. Las fuentes maestras conservan sus IDs privados en Drive.

## V4.9 estados separados
Un registro con número en el archivo pertenece al inventario independientemente de la calidad del identificador. Se contabiliza como radicado registrado; la aptitud para búsqueda exacta y la evidencia judicial son métricas independientes. La revisión técnica conserva el valor original sin modificarlo. No se otorga verificación oficial por la sola existencia de un número en Excel.

## V4.9.1 presentación de identificadores
La tabla, ficha normal y PDF solo muestran como radicado una cadena de 23 dígitos; si el archivo numérico no conserva ese dato, ofrecen consulta por partes. El valor literal de origen se conserva en un detalle técnico plegado y una columna de auditoría de Excel que no se usa como radicado. No se expanden exponentes, redondean ni completan dígitos.

## V5.0 — Inventario editable
Las fuentes TXT privadas VJ_TXT_PROCESOS y VJ_TXT_LIQUIDACIONES se inicializan en PostgreSQL, sin sobrescribir las ediciones ya guardadas. El portal permite crear, editar y eliminar filas de cada listado mediante API autenticada, control de revisión y auditoría. Los números originales se conservan como texto; consecutivos cero no son radicados exactos y no se fusionan por coincidencia. La edición requiere conexión real PostgreSQL, de lo contrario se deshabilita. Las copias de Drive son respaldo inicial, no sustituyen el inventario editado. La base gratuita vence el 12 de enero de 2027.

## V5.1 — Administración visible y cortes seguros
PostgreSQL es el inventario activo; una falla de lectura no sustituye sus ediciones por el TXT inicial. Los botones Editar expediente aparecen en las tablas. Estado manual y actuación oficial se muestran por separado. El histórico conserva evidencia previa cuando falla una nueva consulta, y deduplica actuaciones por identificador. La automatización utiliza únicamente inventario vigente y no restituye registros retirados. CPNU no documenta una API pública: no se presupone disponibilidad de automatización HTTP ni se eluden controles. El conector SQL requiere configuración de red autorizada.

## V5.2 — Revisión Word del inventario general
La versión corregida del Word se transcribe a TSV privado sin conversión numérica. La migración única requiere VJ_WORD_PROCESOS y VJ_WORD_PREVIOUS_SHA; sustituye solamente procesos si la revisión anterior coincide, guarda ambas versiones en auditoría y no vuelve a ejecutarse sobre ediciones posteriores. El listado de liquidaciones se mantiene intacto. Los números de Word se validan estructuralmente, no equivalen a verificación oficial CPNU.
