# Prototipo de medidor de gas — v0.1

Fecha: 20 de diciembre de 2026. Javier Araya.

Primer equipo para cilindro de **45 kg**, configurable tambien para 15, 11 y 5 kg.
El objetivo posterior es un lote de cinco equipos para uso familiar.
Canales: **Telegram y correo**, exclusivamente a los destinatarios de cada equipo.

## Que esta preparado

- Programa de banco ejecutable sin dependencias externas en Python 3.11 o superior.
- Simulacion de un cilindro de 45 kg, avisos de 20 % y 10 % y destinatarios ficticios.
- Receptor de lecturas con clave independiente por medidor y control de duplicados.
- Filtro de tres lecturas consecutivas, separadas al menos 45 s; el firmware propone una por minuto.
- Cola persistente de avisos independiente por destinatario y canal, con reintentos.
- Un aviso de perdida de datos por equipo y por recambio, despues de 15 minutos.
- Plantilla de firmware ESPHome para ESP32 clasico y HX711, con HTTPS y validacion de certificado.
- Pruebas automaticas de calculos, umbrales, reinicios, acceso y destinatarios.

**Esto es un prototipo de software y una propuesta de construccion. No hay equipo fisico construido, firmware compilado ni ensayos reales de precision, intemperie o mensajeria.**
No se han enviado mensajes ni configurado cuentas reales. No hay servicio desplegado en internet.

## Primera prueba, sin comprar ni conectar nada

Descomprime esta carpeta. Instala Python 3.11 o superior y ejecuta desde ella:

```sh
python gas_monitor.py demo
python -m unittest discover -s tests -v
```

La simulacion usa datos inventados: tara 33 kg y calibracion matematica de ejemplo.
Imprime los avisos en pantalla; **no contacta Telegram ni un servidor de correo**.

## Componentes propuestos para una unidad

| Cantidad | Componente | Requisito provisional |
|---|---|---|
| 1 | Plataforma de pesaje | Bastidor rigido, estable y superficie adecuada al aro de apoyo real del cilindro de 45 kg |
| 1 | Celda de carga de puente completo | Clase single-point para plataforma, capacidad nominal orientativa de 150 kg; escoger por dimensiones admisibles, error, deriva y ambiente |
| 1 | Modulo HX711 | Compatible con celda y con senales logicas de 3,3 V del ESP32 |
| 1 | ESP32 DevKit clasico | Wi-Fi 2,4 GHz; confirmar pines del modelo comprado |
| 1 | Fuente USB regulada | Alimentacion adecuada para la placa elegida |
| 1 | Caja y conectores | Resistencia al ambiente; ubicacion electrica definida despues de revisar el lugar de instalacion |
| — | Topes mecanicos y fijaciones | Proteccion contra golpes de recambio, sobrecarga y desplazamiento lateral |

Los 150 kg son una **seleccion inicial**, no un calculo estructural aprobado. Considerar cilindro lleno, plataforma y golpes al apoyarlo. La carga maxima util y la precision se confirmaran con la celda y el montaje seleccionados. La plataforma debe servir de forma estable a los aros de apoyo de los formatos menores; no basta con que la celda soporte el peso.

No se ha elegido proveedor ni existe cotizacion. El precio completo incluye estructura, montaje, calibracion, fuente, caja y alojamiento del servicio de avisos si se usa nube.

## Conexion de banco

| Origen | Destino |
|---|---|
| Celda E+ / E- | Excitacion E+ / E- del HX711 |
| Celda S+ / S- | Entradas A+ / A- del HX711 |
| HX711 DOUT | GPIO25 del ESP32 clasico |
| HX711 SCK | GPIO26 del ESP32 clasico |
| HX711 GND | GND del ESP32 |
| Alimentacion HX711 | Segun ficha del modulo; las senales al ESP32 deben ser de 3,3 V |

No fiarse solo de los colores de los cables: comprobar la ficha de la celda. Los modulos que separan alimentacion analogica y digital necesitan el cableado de su fabricante.

La celda se monta segun su ficha: extremo fijo al bastidor y extremo de carga a la plataforma, con las holguras indicadas. Ningun tornillo, tope, pared o cable debe desviar el peso por fuera de la celda durante la medicion. La manguera debe quedar sin esfuerzo que altere el peso.

## Calibracion y cambio de cilindro

1. Probar inicialmente con masas conocidas, lejos de la instalacion de gas.
2. Con plataforma completa y vacia, tomar varias lecturas HX711 y registrar un valor estable `zero_raw`.
3. Apoyar una masa conocida dentro del rango de trabajo; registrar `loaded_raw` y su masa real `known_kg`.
4. Verificar otros puntos y distintas posiciones de la plataforma. No asumir precision por la resolucion del HX711.
5. Ingresar `tare_kg` leyendo la tara grabada en **ese cilindro**. No utilizar los 33 kg ficticios de la simulacion.
6. Ingresar `nominal_kg`: 45, 15, 11 o 5. Contabilizar accesorios apoyados en la balanza mediante `accessory_kg`.
7. Al recambiar, detener el receptor, actualizar tara/capacidad y cambiar `cycle`, por ejemplo a `recambio-002`. Reiniciar para rearmar las alertas. No modificar esos datos sin cambiar el ciclo.

Calculo: peso del cilindro = (lectura - cero) × masa conocida / (lectura cargada - cero).
Gas restante = peso del cilindro - tara - accesorios. Porcentaje = 100 × gas / capacidad nominal.

La plataforma queda descontada por la calibracion a cero. **No hacer cero automaticamente al encender** con el cilindro encima.
Si falta la tara o calibracion, el receptor guarda la lectura pero no calcula gas ni genera avisos de nivel.
Un peso claramente inferior a la tara se marca como cilindro ausente/inconsistente, no como gas agotado.

## Configurar solo tus destinatarios

```sh
python gas_monitor.py init
```

Esto crea `config.json` con una clave nueva para gas-01. No sobrescribe archivos existentes.
Editar en privado `name`, `nominal_kg`, `tare_kg`, `calibration`, `cycle` y `recipients`.

```json
"calibration": {"zero_raw": 12000, "loaded_raw": 912000, "known_kg": 30},
"recipients": {"telegram": ["ID_CHAT_AUTORIZADO"], "email": ["TU_CORREO"]}
```

**Esos numeros de calibracion son ficticios**, solo muestran el formato. Para Telegram, crear un bot propio, iniciar el chat desde cada cuenta que recibira avisos y registrar los chat_id individuales. Nadie se inscribe automaticamente. Una lista vacia no envia a nadie; el servidor no admite destinatarios dentro de una lectura del sensor.
Para las otras cuatro unidades se agregan entradas gas-02 a gas-05 con clave, tara, calibracion y listas independientes. No se copian destinatarios de una casa a otra automaticamente.
Los cambios de configuracion requieren reiniciar el receptor. Se cancelan envios pendientes a destinatarios que ya no estan permitidos.

## Servicio de Telegram y correo

El receptor necesita un PC o miniPC **encendido permanentemente**, o alojamiento en nube.
Para recibir los cinco equipos de casas distintas se necesita una direccion HTTPS accesible para todos, o un servicio local por casa. Ese alojamiento todavia no esta elegido ni desplegado.

El receptor local por defecto sirve para pruebas en el mismo PC:

```sh
python gas_monitor.py serve
```

Este modo solo simula envios. Para acceso desde el ESP32 se debe usar HTTPS con un certificado valido para el nombre del servidor. Puede proporcionarse directamente con `--tls-cert`, `--tls-key` y `--bind`, o terminar HTTPS en un proxy administrado y mantener el receptor ligado a 127.0.0.1. No publicar el servidor HTTP de pruebas directamente. El firmware mantiene `verify_ssl: true`.

El programa toma las credenciales reales desde variables de entorno:

| Variable | Contenido |
|---|---|
| GAS_TELEGRAM_TOKEN | Token de tu bot |
| GAS_SMTP_HOST | Servidor SMTP de tu proveedor |
| GAS_SMTP_PORT | 465 por defecto; SMTP sobre TLS desde el inicio |
| GAS_SMTP_FROM | Direccion remitente autorizada |
| GAS_SMTP_USER | Usuario SMTP |
| GAS_SMTP_PASSWORD | Credencial SMTP o contrasena de aplicacion admitida por el proveedor |

El programa utiliza SMTP_SSL, no OAuth ni STARTTLS. Comprobar que el proveedor permita ese acceso; no todos lo admiten. El archivo de configuracion y la base SQLite contienen datos privados: protegerlos y no subirlos a repositorios. No enviar contrasenas a traves del chat.

Solo cuando los destinatarios, el contenido de prueba y las cuentas esten configurados, el operador habilita los envios con:

```sh
python gas_monitor.py serve --live
```

El estado real se guarda en otra base distinta del modo simulado. La aceptacion por Telegram/SMTP no garantiza lectura ni notificacion visible en el telefono. Activar avisos en las aplicaciones y comprobar que el correo no vaya a spam.
Si falla un canal, el otro puede completarse y solo se reintenta el fallido. Ante un corte justo entre envio y guardado puede haber duplicados: no existe garantia de entrega exactamente una vez.

## Firmware

Copiar `firmware/secrets.example.yaml` a `firmware/secrets.yaml`, completar Wi-Fi, URL y clave. Usar una URL HTTPS con host propio. La cabecera `authorization` incluye `Bearer ` seguido de la clave de ese medidor.

La plantilla usa ESPHome 2026.12.1, ESP-IDF y placa `esp32dev`:

```sh
esphome config firmware/gas-01.yaml
esphome run firmware/gas-01.yaml
```

No se incluye un binario universal: depende de la placa y del cableado. Las lecturas crudas pueden verse por USB para calibrar. Sin sincronizacion de hora no se transmiten lecturas, para evitar conexiones HTTPS con hora incorrecta.
Si falla una transmision se envia la siguiente muestra, no se reproduce todo el historial de consumo perdido.

## Comportamiento de avisos

- Tres lecturas validas consecutivas bajo 20 % generan un aviso por cada destinatario permitido y canal.
- Bajo 10 % se exige de nuevo confirmacion y se genera un segundo aviso.
- Si el primer nivel confirmado ya es <=10 %, se manda solamente el critico.
- Variaciones alrededor del umbral no vuelven a generar el mismo aviso durante ese recambio.
- Reiniciar el receptor conserva el historial en SQLite; cambiar `cycle` lo rearma.
- Despues de 15 minutos sin nuevas muestras se genera un aviso de datos desactualizados (maximo uno por ciclo en esta version).
- Si el propio receptor o su internet se apaga, no puede avisar: falta supervision externa de ese servicio.
- Esta version envia alertas; **todavia no atiende consultas por Telegram** ni calcula dias restantes.

## Ensayo propuesto antes de instalar en las casas

Objetivos de aceptacion iniciales, no resultados medidos:

- Error de pesaje objetivo <=0,2 kg en puntos de trabajo verificados con referencia apropiada.
- Repetibilidad al retirar y recolocar la misma masa; comparar centro y extremos de la plataforma.
- Carga estatica de 72 horas y ciclos de temperatura representativos: registrar deriva y ajustar seleccion de celda si no cumple.
- Probar umbrales para 45, 15 y 11 kg; para 11 kg el 10 % son 1,1 kg, por lo que el error absoluto importa.
- Probar corte de Wi-Fi, reinicio, falta de sensor y recuperacion sin falsos niveles.
- Enviar mensajes de prueba solo a destinatarios configurados, verificar ambos canales y revocacion.

La precision real debe medirse; 24 bits del conversor no son 24 bits de precision util.
Mantener electronica comun y fuente fuera de zonas donde pueda acumularse gas. Una caja cerrada por si sola no es proteccion contra atmosfera explosiva. Revisar la ubicacion antes de instalar. Este sistema estima combustible restante; no detecta fugas ni reemplaza un dispositivo de seguridad de gas.

## Pendientes para fabricar la muestra

- Medir diametro del aro de apoyo y espacio disponible para el cilindro de 45 kg.
- Confirmar lugar, intemperie y posicion de la electronica/fuente.
- Elegir celda/plataforma concretas y verificar comportamiento a carga permanente.
- Definir PC local o alojamiento para el receptor y configurar cuentas.
- Ensamblar, compilar/cargar firmware, calibrar y ejecutar ensayos fisicos.
- Despues de aceptar la muestra, cotizar las otras cuatro unidades.

## Fuentes tecnicas

- HX711 y calibracion: https://esphome.io/components/sensor/hx711/
- HTTPS y cuerpo JSON: https://esphome.io/components/http_request/
- Hora: https://esphome.io/components/time/sntp/
- Telegram: https://core.telegram.org/bots/api#sendmessage
- Correo con TLS: https://docs.python.org/3/library/smtplib.html
- Tara del cilindro: https://gasco.cl/ConsejosPedidoCilindro/
- Guia de celdas: https://phidgets.com/docs/Load_Cell_Guide
