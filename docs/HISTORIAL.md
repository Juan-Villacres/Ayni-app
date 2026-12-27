# Historial de Ayni (versiones 0.6 a 0.13)

> Registro de cómo fue creciendo Ayni. Algunas reglas descritas aquí cambiaron en versiones
> posteriores (por ejemplo, desde la v0.12 solo pueden registrarse personas mayores de edad, y desde
> la v0.13 los lazos se proponen de a dos). Lo vigente está en el [README](../README.md) y en el código.


> *Ayni*: en kichwa y quechua, la reciprocidad: hoy por ti, mañana por mí.
> Lo que sabes hacer vale. Ofrécelo, recibe lo que necesitas y deja que la red cierre el círculo, sin dinero.

Ayni implementa el mecanismo del artículo de Juan Villacrés,
*Agent-Based Model and Machine Learning for the Analysis of Barter Regulated by
Lotka-Volterra Equations in an Artificial Society*
([código original](https://github.com/Juan-Villacres/TFM-ABM-Barter-Society)), y lo lleva a una
feria digital pensada para las ferias, colectivos y espacios culturales alternativos de Quito.

**Cómo funciona**

1. **Registro con perfil.** Cada persona cuenta qué le interesa y qué sabe hacer (oficio, profesión,
   aquello para lo que es buena). Edad mínima: 16 años.
2. **El par necesario.** Se participa ofreciendo y pidiendo a la vez: «Publicar» pide las dos cosas juntas.
   La oferta entra a la feria y el deseo a «Se busca» en el mismo momento. Una publicación sin su pareja
   no entra al banco ni a las rondas; para pedir algo nuevo hay que volver a ofrecer algo.
3. **La feria.** El banco de ofertas, con nombre de quien ofrece, ordenado por afinidad semántica con tus
   intereses y tus últimos deseos. Cada tarjeta muestra su afiche suprematista; al abrirla aparecen las
   fotos reales. Tus propias ofertas también están, marcadas como «Tuya».
4. **Disputas → Lotka-Volterra mutualista.** Si varias personas desean lo mismo, recibe quien tenga la
   mayor derivada de su capacidad de trueque, `ẋ = r·x·(1 − αx + βy)` (parámetros del repositorio original).
   Nadie paga ni negocia precios: el requisito es la disponibilidad.
5. **Lazos.** Con las asignaciones decididas se buscan ciclos A→B→C→A (hasta 5 personas); lo que no cierra
   un ciclo va por reciprocidad generalizada dentro de la banda `[0, 2·K₀]`.
6. **Punto de encuentro.** En el chat de cada lazo se propone un lugar, con mapa de OpenStreetMap y enlaces
   para abrirlo en Google Maps u OpenStreetMap. Si en el lazo hay una persona menor de edad, solo se
   proponen lugares públicos y no se comparte la ubicación en vivo.
7. **Fotos y moderación.** Fotos sin metadatos ni GPS. Se publican al instante, salvo las que el detector de
   desnudos (NudeNet, libre) bloquea; el texto pasa por el filtro de palabras prohibidas. Reportes y panel
   de moderación.

8. **Códigos de cumplimiento.** Cuando un lazo se acuerda, quien recibe ve un código de 4 dígitos. Al recibir,
   se lo dice en persona a quien le entregó, y esa persona lo registra en la app: así queda su cumplimiento y
   cambia la capacidad de trueque. Para **aceptar lazos nuevos** hay que haber registrado lo prometido
   (con 3 días de gracia). Hay **dos excepciones**; la tercera vez se piden explicación y hasta 3 fotos de
   prueba, que revisa moderación. Sin pruebas: **1 mes** sin ofrecer ni pedir; la siguiente vez **8 meses**;
   la tercera, **exclusión definitiva**. Quien entregó y no recibió el código puede pedir a moderación que
   registre su entrega con pruebas.
9. **Plazo de 2 días.** Si un lazo propuesto no lo aceptan todas sus personas en 2 días, expira y la ronda
   siguiente busca a otras personas para hacer el match.
10. **Chat por pareja.** Cada entrega tiene su conversación privada entre quien da y quien recibe, con lugar de
    encuentro y mapa.
11. **Reseñas y vínculos.** Solo reseña quien RECIBE, sobre lo que recibió: así el perfil de cada persona
    muestra cómo cumple al dar. Los vínculos (ícono: el Rebis) cuentan con cuántas personas distintas cumplió.
12. **Se busca.** El banco de deseos todavía sin lazo, una tarjeta por deseo y **anónimo**: se ve qué se
    necesita, no quién lo pide, para evitar comparaciones y celos. «Puedo ofrecerlo» abre «Publicar» ya lleno.
13. **Minga.** Actividades colectivas: mingas con pico y pala, ferias, conversatorios, cultura, fiestas,
    deporte. Una **propuesta** lleva objetivo, lugar (con mapa), fecha y hora, a quién le puede interesar y un
    plazo para apuntarse; quienes se apuntan entran a un chat grupal. Una **difusión** da a conocer algo que
    ya existe. Cada tarjeta muestra el afiche subido tal cual.

14. **Capacidad inicial según el barrio.** Ya no todas las personas empiezan con K₀ = 10: la capacidad inicial es
    `K₀ · r`, con `r = plusvalía del barrio / plusvalía promedio de los barrios con dato`. Así la app refleja la
    desigualdad real y el árbitro Lotka-Volterra sabe a quién priorizar. Datos en `ayni/data/plusvalia_quito.csv`
    (índice de Plusvalía 2025 por Administración Zonal y parroquia; Geo Propiedades 2026 por sector) y
    `ayni/data/barrios_quito.csv` (83 barrios → su zona). Son texto simple y editable.
15. **Perfil «red social».** Portada (por defecto, recortes de color a lo Matisse; o la que suba la persona), foto de
    perfil opcional (si no hay, iniciales), seguidores y seguidos, ofertas cumplidas y la **tasa de cumplimiento**
    con su óptimo `(n−1)/n`, y hasta tres imágenes de «lo que hago» que se ven como historias al tocar la foto.
16. **Menú ☰**, **guía de uso** en historias (siete carteles), **Acerca de Ayni** con el manifiesto,
    **avisos** cuando la otra persona acepta (en la app y en el navegador; no hay avisos por correo).
17. **Servicios profesionales** como categoría; estrellas de quien ofrece en cada tarjeta de la feria; la foto
    del producto puede mostrarse en la tarjeta si la persona lo elige; la difusión de Minga no tiene chat.

**Imagen.** El ícono es el círculo de la reciprocidad con dos flechas, en los tres colores de «La danza»
de Matisse (azul, bermellón, verde) sobre negro. Los carteles de la guía y del manifiesto (`ayni/static/arte/`,
son murales elegidos por la comunidad (`mirada.jpg` para la guía; el díptico para el manifiesto); se cambian
reemplazando esos archivos por otros con el mismo nombre. Cartel chicha + vanguardia de 1917: constructivismo (rojo, negro, papel, diagonales, letra
condensada), suprematismo (las ofertas sin foto tienen su propio afiche de figuras puras), campos de
puntos a lo Signac y claroscuro cálido a lo Nerdrum en el modo oscuro.

Todo es software libre: Python + Flask + SQLite + Pillow + JavaScript sin dependencias. Licencia **AGPL-3.0**.
La tipografía TeX Gyre Heros Condensed se incluye bajo la GUST Font License.

## Cómo reparte la red

- **Emparejamiento por significado.** `ayni/engine/semantic.py` reduce cada palabra a su raíz (lematizador
  Snowball para español, con diminutivos: *perrita → perr*) y la busca en un léxico de conceptos
  (`ayni/data/conceptos.txt`): *cuido mascotas* coincide con *que paseen a mi perro*, *equitación* con
  *montar a caballo*, *muela* con *odontóloga*. Tolera una errata (*inglez*). Si el deseo pide una acción
  (reparar, enseñar, cuidar, llevar) y la oferta no la da, no hay coincidencia (*reparar computadora* ≠
  *vendo computadora*). Los casos están en `tests/test_semantic_pairs.py`: si encuentras un error, se agrega
  ahí y se corrige el léxico.
- **Dos deseos sin haber dado.** Cada persona puede tener a lo sumo `MAX_UNPAID_WANTS` (2) deseos con lazo
  activo o saciados sin haber cumplido una oferta. Cada entrega registrada con código habilita uno más. Los
  demás deseos que ya tienen con quién aparecen en Lazos como «en espera», sin botones.
- **Varias ofertas para un deseo: gana la más antigua.** Si W desea algo y X, Y, Z lo ofrecen (en ese
  orden, antes o después del deseo), el único lazo es W–X; Y y Z no lo ven.
- **Retos Lotka-Volterra en vivo.** Mientras un lazo no esté aceptado por ambas partes y llegue otra persona
  que desea lo mismo, se enfrentan con las ecuaciones; si gana la recién llegada, el lazo anterior se disuelve y las
  tres personas reciben la explicación. Los duelos se ven en Yo › Transparencia.
- **Rechazados desaparecen** de Lazos para todas las personas del lazo.
- **La feria muestra todas las ofertas** (aunque tengan un lazo propuesto: se puede competir por ellas);
  **Se busca** solo los deseos que aún no tienen ningún emparejamiento.
- **Lo cumplido sale** de la feria y de Se busca al registrar el código, y queda en **Historial** (menú
  lateral).  No se borra de la base: queda archivado (`active=2`), porque el historial y moderación lo usan.
- Quien te sigue recibe un aviso cuando publicas una oferta nueva.
- **Mensajes**: un solo lugar con los chats de cada intercambio, de cada minga y mensajes directos
  (no se permiten mensajes directos con menores de edad).
- **Tres caminos al mismo formulario**: «+» o «Dar y recibir» (par completo); tocar una oferta de la feria
  (ya es tu deseo, solo falta lo que ofreces); tocar un deseo de «Se busca» (escribes lo que ofreces
  realmente).

## Probarlo en tu computadora (5 minutos)

```bash
python3 -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/seed_demo.py          # opcional: comunidad de ejemplo (contraseña ayni123)
python -m ayni                      # abre http://localhost:8000
```

Entra como `ana`: verás la feria ordenada según sus intereses. El lazo camisa → inglés → muela (ana, beto, carla) ya está cumplido y con reseñas; hay otros lazos esperando respuesta.
`ana` es la administradora (**Yo → Moderación**). `mateo` tiene 17 años: abre uno de sus lazos para ver las salvaguardas.
Entra como `elena` (gasfitera) y abre **Se busca**: primero verás lo que ella puede resolver.
En **Minga** hay cinco actividades; entra como `lucia` o `hugo` y abre la minga de huerto para ver su chat grupal.
Entra como `elena` y abre su entrega directa: en «¿Por qué me tocó a mí?» está el duelo Lotka-Volterra
contra `fabian`.

Para que otras personas lo usen desde su celular en la misma red: `python -m ayni --host 0.0.0.0`
y abre `http://IP-de-tu-computadora:8000`; el navegador ofrecerá «Instalar aplicación» (es una PWA).

## Emparejamiento semántico híbrido (v0.8)

Decidir si una oferta sacia un deseo es el corazón de Ayni.  Desde la v0.8 lo hace un modelo **híbrido**:

1. **Bi-encoder** (`sentence-transformers`, `paraphrase-multilingual-MiniLM-L12-v2` **afinado para Ayni**,
   en `modelos/minilm-ayni`).  Cada deseo y cada oferta se convierte, por separado, en un vector de 384
   números; frases con sentido parecido quedan cerca aunque no compartan palabras (*alfarería ~ cerámica*).
   El afinado (`scripts/afinar_bi_encoder.py`) le enseña, con ~3 900 pares sintéticos
   (`scripts/pares_sinteticos.py`), que en un trueque importa la **intención**: *clases de guitarra* no se
   sacia con *vendo guitarra*.  El bi-encoder también hace de filtro: descarta lo lejano (coseno < 0.56).
2. **Cross-encoder** (`BAAI/bge-reranker-v2-m3`, en `modelos/reranker`, opcional).  Lee deseo y oferta
   **juntos**; capta mejor la intención.  Solo se usa con los candidatos del bi-encoder y cada par se lee
   una sola vez (se guarda en la tabla `rerank_cache`).
3. **Reglas del léxico** (`ayni/data/conceptos.txt`): afinidad léxica, si falta la acción que pide el deseo
   (reparar, enseñar, cuidar, llevar), si lo específico quedó sin cubrir, y si las categorías son la misma
   o vecinas (*Salud ~ Servicios profesionales*; «Otros» no cuenta en contra).
4. Una **regresión logística** combina todo en una probabilidad (`ayni/data/hibrido.json`, la escribe
   `scripts/entrenar_hibrido.py`).  Salvaguarda: si falta la acción pedida, no hay match.

**Qué tan bien funciona** (validación cruzada sobre 192 pares escritos a mano, `ayni/data/pares_etiquetados.csv`,
elegidos a propósito difíciles; cada par se evalúa con un modelo que no lo vio):

| Método | Exactitud | Precisión | Recall |
|---|---|---|---|
| Solo léxico (v0.7) | 83 % | 89 % | 85 % |
| Bi-encoder afinado + reglas | 87 % | 90 % | 91 % |
| Bi-encoder afinado + cross-encoder + reglas | **90 %** | **91 %** | **93 %** |

Para mejorarlo: cuando la app se equivoque, agrega el par a `pares_etiquetados.csv` y corre
`python scripts/entrenar_hibrido.py` (un minuto).  Si cambias el modelo, vuelve a afinarlo.

Instalación de los modelos (≈ 3 GB; la carpeta `modelos/` ya los trae en la versión del escritorio):

```bash
pip install -r requirements-ia.txt
```

Sin `sentence-transformers` o sin `modelos/`, la app funciona con el léxico solo (como en la v0.7).
`AYNI_EMBEDDINGS=<ruta|off>` y `AYNI_RERANKER=<ruta|off>` cambian o apagan cada modelo.

Filtro de desnudos: `pip install -r requirements-fotos.txt` (solo NudeNet, ~100 MB).

## Novedades de la v0.13

- **Lazos solo de dos personas en «Mis lazos».**  Los círculos de tres o más igual se cierran, pero como lazos
  de a dos encadenados (cada entrega es su propio lazo).  Sin «retos en vivo»: un lazo propuesto no se le quita a nadie.
- **Capacidad de trueque solo al registrar el código.**  No hay unidades comprometidas; para proponer un par hace
  falta al menos 1 unidad; ya no hay techo para recibir (antes 20).
- **Ciclos:** duran hasta el mínimo de la varianza (sin plazo de un mes).  Al llegar al mínimo, Ayni solo avisa al
  administrador: no aplica jubileo ni bonos (`AYNI_BONUS_ON=1` los vuelve a activar).
- **Plazos:** ocasional 2 días para aceptar y 2 para entrar al chat; instancia de permanente, 1 y 1.  Pausa de 4 días
  entre dos personas tras un lazo expirado, rechazado o disuelto.  El aviso «entra al chat» dice cuánto falta.
- **«En un lazo»:** la oferta y el deseo siguen en la Feria y en «Se busca», inactivos, con su plazo; en una oferta
  ocasional se puede pedir «avísame si vuelve a estar disponible».
- **Inactividad:** dos lazos seguidos disueltos porque la persona no respondió (no aceptó o no entró al chat): 15 días
  inactiva; la segunda vez, sus pares expiran y vuelve con «Regresar a Ayni».
- **Presentación** (antes «Guía») al entrar por primera vez, y **Guía de uso** animada por entorno (una vez en cada
  uno) y completa en el menú.  El juego **«La caída de Banana»** está en ☰ → Juega.
- «¿Olvidaste tu clave o usuario?» solo con el correo; el barrio ya no se edita desde «Editar».

## Novedades de la v0.11

- **Ofertas permanentes.**  En «Lo que ofreces» se puede marcar *Oferta permanente*, con días y horas.
  Para el algoritmo es una serie de ofertas ocasionales: al cumplirse (código registrado) la oferta se
  archiva y en el mismo instante nace otra igual, con la hora de ahora.  Así compite como recién
  publicada y no le quita el turno a quien ofreció lo mismo después (regla de la oferta más antigua).
  En la Feria se ve continua (mismas fotos y textos, editables desde Yo).  Dura un mes.  Cada
  renovación da un **deseo guardado**: se elige en ese momento o después, en ☰ → *Deseos guardados*
  (solo «Lo que deseas»).  Código: `ayni/permanentes.py`, tabla `reserved_wants`.
- **Delivery.**
  - Al tomar un pedido se lee (con permiso) dónde está quien reparte: el tiempo suma el tramo hasta la
    recogida y el de la recogida a la entrega, y se promedia con su estimado.  La ubicación no se guarda.
  - Competencia como en el resto de la red: el pedido le llega primero a quien tiene prioridad (quien
    fue elegido en la Feria, luego quien reparte en ese sector, luego la oferta de reparto más antigua),
    con `PRIORIDAD_MIN` = 3 minutos de ventaja para cada turno.  Quien reparte ve sus pedidos ordenados
    como en las disputas (primero quien tiene menos capacidad de acceso).
  - Cancelar el pedido (antes de que lo recojan), soltar un pedido tomado, dejar de repartir.
  - Repartir de forma permanente (cada delivery cumplido da un deseo guardado); el reparto ocasional
    termina con el primer delivery cumplido.  Placa y foto de la cara de quien reparte (una vez, editables).
  - Número rojo sobre la moto: pedidos que puedes tomar ya y tus pedidos en curso.  Lo cumplido o
    tomado por otra persona sale de la lista (queda en el Historial).
  - Quien pidió califica el delivery (estrellas y, si quiere, reseña).
- **Reseñas junto al código.**  Quien recibe califica en la misma caja del código, antes o después de
  registrarlo; las estrellas están fuera de la caja de texto (se puede calificar sin escribir) y se
  pueden corregir.  En el perfil: «personas a quienes cumplió» y cuántas de las veces que cumplió le
  dejaron reseña.
- **Mensajes.**  Punto de encuentro con calle principal y la que la cruza (mapa propio, afinable a
  mano); se abre solo en Google Maps (enlace gratuito).  Arreglado: los mapas del chat se iban
  encogiendo.  «Conversar con…» se pone rojo con el número de mensajes sin leer.  «Usar mi ubicación»
  reintenta con menos precisión y explica qué falló (permiso, https o señal).
- **Avisos push gratuitos** (Web Push con VAPID; `ayni/push.py`, requiere `cryptography` y https):
  solo dos momentos suenan, vibran y encienden la pantalla: *posible lazo por aceptar* y *lazo acordado*
  (con un sonido más triunfal).  Las llaves se crean solas en `vapid.json`, junto a la base de datos.
  Con la app abierta, los sonidos los genera el navegador (sin archivos).
- **Mejoremos Ayni juntos** (☰): ideas y errores; moderación los ve y los marca como vistos o hechos.
- Foto de perfil editable (📷), categoría opcional al publicar, sin aviso por correo (provisional),
  nuevos íconos (Minga: hoz y pala; luna y sol), textos de búsqueda, orden de «Acerca de Ayni».

## Novedades de la v0.10

- **Buscar calles para el delivery.**  En «Pedir delivery», para la recogida y la entrega se escribe la
  *calle principal* y la *calle que la cruza*; al elegir las dos, el punto se pone solo en la esquina
  (con número de casa opcional).  Tolera faltas de ortografía, tildes y abreviaturas («av 6 de dic»,
  «amazonsa») y ordena por cercanía al barrio.  Todo sale de OpenStreetMap, guardado en
  `ayni/data/calles_quito.json.gz` (12 565 calles y 28 529 esquinas, 673 KB), sin servicios externos.
  Para rehacerlo: `python scripts/construir_calles.py calles_quito.json`.
- **Navegar con Google Maps** para quien reparte (ver «Delivery») y **mensajes** en cada delivery para
  coordinar: quien reparte escribe a quien pidió (y a quien entrega la cosa, si es otra persona), y quien
  pidió escribe a quien reparte.
- **El código lo tiene quien pide**: en todo intercambio, quien recibe ve el código y se lo da a quien
  cumplió; en el delivery, quien pidió el delivery se lo da a quien lo llevó.
- El delivery ya no aparece entre las categorías de ofertas y deseos: se pide desde el botón con la moto
  (barra inferior) o desde el menú lateral.  Sale «Transporte»; «Ropa y calzado» pasa a
  «Ropa, accesorios y calzado».
- Logo: la versión E (maíz y tinta) es el ícono instalado; la B (noche y tejido) va dentro de la app.
- «Acerca de Ayni» es una sola diapositiva con el texto del autor y tres enlaces.

## Novedades de la v0.9

- **Delivery con mapa.** Se pide desde Delivery, desde «+»/«Dar y recibir» (eligiendo *Entregas/Delivery* en «Lo
  que deseas») o tocando una oferta de entregas en la Feria (esa persona queda como la elegida).  Es obligatorio
  marcar en el mapa el punto de recogida y el de entrega y escribir la dirección (calle principal, la que la cruza
  y el número); barrio y referencia («en la esquina del Rey del Menudo») son opcionales.  Como todo en Ayni, va en
  par: hay que ofrecer algo.  El mapa usa teselas libres de OpenStreetMap y es código propio (sin librerías ni
  servicios de pago).  Quien reparte ve los puntos exactos y la dirección al tomar el pedido; antes solo la zona.
- **Repartir** es una oferta: sectores (Norte, Centro, Sur, Valles) o barrios, días y horas, y lo que deseas.  Los
  pedidos de tu zona aparecen primero.  Los intercambios de servicios (clases, cuidados…) no ofrecen delivery.
- Lo cancelado o cumplido no se acumula en Delivery: queda solo el último hasta el siguiente pedido; lo cumplido va
  al Historial.  La pantalla se actualiza sin parpadear.
- **Lazos**: primero los acordados, luego los que esperan respuesta; los cumplidos van al Historial.
- **Avisos**: «Hay una posible entrega para ti» (si recibes) y «Alguien solicita tu ofrecimiento» (si das).
- **La Red**: una barra por persona (su capacidad de trueque), explicada para todo público; el Gini, en un botón.
- **Bloquear** a una persona: no puede escribirte, seguirte ni ver tu perfil.  Reportar perfil incluye racismo y
  fascismo.
- **Moderación**: NudeNet (desnudos) corre con onnxruntime o, si no existe para tu versión de Python (p. ej. 3.15
  en Windows), con el motor de OpenCV (`ayni/nudity.py`; mismo resultado, medido).  La lista de texto prohibido
  se reforzó para proteger a niñas y niños (acercamiento, menores + contenido sexual), contra la trata (venta de
  personas, captación con «viaje pagado») y contra la venta de drogas (incluida la jerga: «perico» solo se bloquea
  si va con «gramo», «dosis»…).  Se probó también un filtro «por significado» con los modelos, pero no separaba
  bien lo ilegal de lo normal, así que no se usa.
- **Revisión de la capacidad inicial** (`ayni/precios.py`, `data/precios.csv`): tras 5 intercambios dando y 5
  recibiendo, se eligen 3 al azar y, según su nivel de precio, el numerador de r sube o baja 1 o 2 desviaciones
  estándar de la plusvalía (sin pasar del barrio más caro ni del más barato).  La tabla de precios la escribió
  Claude con precios típicos de Quito: no existe una base pública gratuita con esa clasificación.
- Logo: el petroglifo; versión «tejido de colores» como ícono instalado y «maíz y tinta» dentro de la app.

## Delivery (v0.8)

Botón **Delivery** en la barra inferior.  Cuando un lazo está acordado, quien da o quien recibe pide el
delivery (barrio y referencia de recogida y de entrega).  Quienes publican una oferta en la categoría
**Entregas/Delivery** ven los pedidos en «Repartir», toman uno y dicen, si quieren, cuánto creen que
tardarán.  El tiempo mostrado es el promedio entre ese estimado y el de la ruta; sin estimado, el de la ruta.
Botones **Recogí** (avisa a ambas partes, con la hora estimada de llegada) y **Entregué**.  Desde la v0.10
el **código del delivery** lo tiene siempre quien lo pidió: lo ve en cuanto alguien toma el pedido y se lo da
a quien reparte al recibir; con él, quien llevó registra que cumplió (cuenta como una oferta cumplida suya).

**Navegación (v0.10).**  Quien reparte tiene el botón **Navegar con Google Maps**, que abre un enlace
público de Google (Maps URLs: gratuito, sin clave ni cuenta de desarrollador).  Al tomar el pedido el viaje
va desde donde está quien reparte (Google usa su GPS), con parada en la recogida y destino en la entrega;
después de «Recogí», solo hasta la entrega.  Se abre directo en modo de navegación, en moto.  Ayni no llama
a ninguna API de Google: solo arma el enlace.

**Tiempo, sin servicios de pago.**  Ninguna API que cobre después (el botón de navegación es solo un enlace).  Las calles de Quito
vienen de OpenStreetMap (libres); `scripts/construir_rutas.py` calcula una vez, con Dijkstra y velocidades
de moto por tipo de vía, la tabla `ayni/data/tiempos_barrios.csv`.  La app ajusta por franja horaria y día
(`ayni/rutas.py`: hora pico de la mañana ×1.55, de la tarde ×1.60, fin de semana ~×1.1…) y aprende de los
viajes reales (de «Recogí» a «Entregué») una corrección que se acerca a la realidad con cada delivery.
Una PWA no puede seguir el GPS con la pantalla apagada, por eso no hay mapa con la moto moviéndose.

La tabla actual cubre los 83 barrios de `barrios_quito.csv` (6 806 viajes): 69 ubicados con datos de
OpenStreetMap y 14 con una ubicación aproximada escrita a mano (`barrios_coords_manual.csv`, ±1 km).
Para rehacerla (por ejemplo, al agregar barrios), baja las calles y lugares de Overpass y corre
`python scripts/construir_rutas.py calles_quito.json lugares_quito.json zonas_quito.json`.

## Moderación

- La primera cuenta creada es la administradora. Desde **Perfil → Moderación** puede sumar moderadoras.
- Las listas `ayni/data/prohibido.txt` y `ayni/data/conceptos.txt` son texto simple: edítenlas en comunidad
  y reinicien el servidor.
- El filtro de texto no guarda lo que bloquea: solo impide publicarlo. Los chats no se leen
  automáticamente; solo se revisan los mensajes que alguien reporta.

## Ponerlo en internet

```bash
docker build -t ayni .
docker run -d -p 8000:8000 -v ayni-data:/data \
  -e AYNI_SECRET_KEY="$(python3 -c 'import secrets;print(secrets.token_hex(32))')" \
  -e AYNI_DEMO=0 ayni
```

Ponlo detrás de un proxy con HTTPS (Caddy o nginx + Let's Encrypt). Sirve en cualquier VPS pequeño.
Con `AYNI_DEMO=0` solo la primera cuenta creada (administración) puede forzar rondas.

## Configuración (variables de entorno)

| Variable | Defecto | Significado |
|---|---|---|
| `AYNI_LV_R`, `AYNI_LV_ALPHA`, `AYNI_LV_GAMMA`, `AYNI_LV_BETA` | 0.01, 0.2, 0.2, 0.1 | Parámetros LV |
| `AYNI_LV_HORIZON` | 0 | 0 = derivada en el presente; >0 = integra antes con `odeint` (como el cuaderno) |
| `AYNI_MAX_UNPAID_WANTS` | 2 | Deseos que se pueden saciar antes de haber cumplido una oferta (cada entrega habilita uno más) |
| `AYNI_K0` | 10 | Capacidad inicial (equilibrio) |
| `AYNI_RECEIVE_CEILING` | 20 | Techo para recibir sin dar en el mismo lazo |
| `AYNI_ALLOW_DIRECT` | 1 | Permite entregas directas (reciprocidad generalizada) |
| `AYNI_MAX_LOOP_LEN` | 5 | Máximo de personas por lazo |
| `AYNI_ROUND_SECONDS` | 30 | Frecuencia de búsqueda de lazos |
| `AYNI_PROPOSAL_TTL_MIN` | 2880 | Minutos para que todas las personas acepten un lazo (2 días) |
| `AYNI_FULFILL_GRACE_DAYS` | 3 | Días para entregar antes de que cuente como pendiente |
| `AYNI_MAX_EXCEPTIONS` | 2 | Veces que se puede aceptar sin haber registrado códigos |
| `AYNI_MAX_CODE_TRIES` | 5 | Intentos por código |
| `AYNI_JUBILEE_ETA` | 0.5 | Fracción de la distancia a K₀ que se perdona al cerrar ciclo |
| `AYNI_BONUS_LAMBDA` | 0.5 | Intensidad del bonus por tiempo relativo > 1 |
| `AYNI_CYCLE_MAX_DAYS` | 30 | Duración máxima de un ciclo económico |
| `AYNI_MATCH_THRESHOLD` | 0.45 | Afinidad semántica mínima en la misma categoría |
| `AYNI_CROSS_THRESHOLD` | 0.80 | Afinidad mínima para emparejar entre categorías distintas |
| `AYNI_EMBEDDINGS` | paraphrase-multilingual-MiniLM-L12-v2 | Modelo neuronal (`off` para desactivar) |
| `AYNI_IMAGE_REVIEW` | auto | `auto` (publica todo salvo lo que el detector bloquea), `manual` (revisión humana previa), `off` |
| `AYNI_IMAGE_REJECT` | 0.5 | Probabilidad de desnudo a partir de la cual se bloquea una foto |
| `AYNI_TZ_OFFSET_HOURS` | -5 | Hora local de la red para las fechas de Minga |
| `AYNI_SMTP_HOST`, `AYNI_SMTP_PORT`, `AYNI_SMTP_USER`, `AYNI_SMTP_PASSWORD`, `AYNI_SMTP_FROM` | — | Correo para confirmar direcciones y recuperar la clave (o el archivo `correo.ini`, ver `correo-ejemplo.ini`) |
| `AYNI_MAX_PHOTOS` | 3 | Fotos por publicación |
| `AYNI_MEDIA_DIR` | `media/` junto a la base | Carpeta de las fotos |

## Estructura

```
ayni/engine/        motor puro, sin base de datos (lo que hay que entender)
  lv.py             árbitro Lotka-Volterra mutualista
  matching.py       compatibilidad oferta ↔ deseo
  semantic.py       afinidad semántica: léxico de conceptos + embeddings opcionales
  clearing.py       ronda: disputas → lazos → reciprocidad generalizada
  fairness.py       varianza, Gini, detector de ciclo, bonus, jubileo
ayni/feria.py       orden de la feria y de los pedidos según cada perfil
ayni/data/          conceptos.txt (léxico) y prohibido.txt (filtro): editables
ayni/moderation.py  filtro de texto y detector de imágenes
ayni/media.py       validación y limpieza de fotos
ayni/service.py     ciclo de vida de los lazos sobre SQLite
ayni/app.py         API REST + servidor
ayni/static/        interfaz (PWA): app.js, styles.css, fuentes, ícono
sim/                reproducción del artículo y validación del motor
tests/              pruebas (pytest)
scripts/seed_demo.py comunidad de demostración
```

## Validación

```bash
pip install -r requirements-dev.txt
pytest                         # 119 pruebas
python -m sim.simulate_paper   # genera sim/resultados.png
```


## v0.12 (segunda tanda)

- **Solo personas mayores de edad** (18 años o más).  Una sola casilla: «Tengo 18 años o más y acepto la política de privacidad y los términos de uso».
- **Correo opcional, solo para recuperar la clave.**  Se confirma con un enlace; «¿Olvidaste tu clave?» envía un enlace de un solo uso (1 hora).
  Plan B gratuito: una cuenta de Gmail con contraseña de aplicación.  Copia `correo-ejemplo.ini` como `correo.ini` y llénalo.
- **Delivery con personas:** al pedirlo se puede indicar quién entrega la encomienda al repartidor y quién la recibe («Yo» primero).
  Todas ven la misma caja (mapa, tiempos, repartidor con foto, nombre y placa).  Quien reparte ve a todas, con su foto, su papel y un botón de mensaje.
  Quien pide puede subir o tomarse una foto para quien reparte (si no, se ve su foto de perfil).
- **Pestaña «Involucrado en una entrega»** con su número (que también suma en la moto) y **chat grupal** del delivery (quien pide, entrega y recibe).
- **Avisos de delivery que suenan y vibran:** cuando te incluyen, cuando alguien toma el pedido y, para quien reparte, cuando hay un pedido.
