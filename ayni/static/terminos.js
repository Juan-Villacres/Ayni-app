/* Ayni · Política de privacidad y términos de uso (BORRADOR v0.12, 9 de diciembre de 2026).
   Este texto es un borrador para que la comunidad y una abogada o abogado lo revisen
   antes de publicar Ayni.  Se carga antes de app.js y se muestra en la app. */
const TERMS_HTML = `
<h2>Política de privacidad y términos de uso de Ayni</h2>
<p class="small muted">Versión del 9 de diciembre de 2026. Para aceptarla basta con marcar la casilla «Tengo 18 años o más y acepto…»: no hay que firmar
ni escribir tu nombre. Si cambia en algo importante, te pediremos aceptarla de nuevo de la misma forma.</p>

<h3>1. Qué es Ayni</h3>
<p>Ayni es una comunidad de trueque sin dinero que funciona en Quito, Ecuador. Cada persona ofrece algo que sabe hacer o tiene,
y a la vez pide algo que necesita (el «par oferta-deseo»). Un algoritmo, basado en las ecuaciones de Lotka-Volterra mutualistas,
decide quién recibe cuando varias personas quieren lo mismo y arma círculos de intercambio («lazos»). Ayni es software libre
(licencia AGPL-3.0): cualquiera puede revisar cómo funciona. No tiene publicidad ni vende datos.</p>
<p><b>Responsable del tratamiento de tus datos:</b> el equipo que administra Ayni, en Quito, Ecuador. Puedes escribirle desde la app,
a Moderación en Mensajes o en ☰ → Mejoremos Ayni juntos, o responder a cualquier correo que te llegue de Ayni.</p>

<h3>2. Qué datos guardamos y para qué</h3>
<ul>
<li><b>Tu cuenta:</b> nombre que muestras, usuario, contraseña (guardada cifrada, nadie puede leerla), ciudad, barrio y año de
nacimiento. El barrio sirve para calcular tu capacidad inicial de trueque según la plusvalía; el año, para comprobar que eres mayor de edad.</li>
<li><b>Tu correo, solo si lo das:</b> es opcional. Lo usamos únicamente para confirmar que es tuyo y para enviarte un enlace si olvidas
tu clave. No te enviamos avisos, boletines ni publicidad, y nadie más en Ayni lo ve. Si no lo das, no podremos recuperar tu clave.</li>
<li><b>Tu perfil, si lo completas:</b> foto, portada, lo que sabes hacer, intereses, una descripción y hasta 3 imágenes de «Lo que hace/ofrece».</li>
<li><b>Tus publicaciones:</b> ofertas, deseos, fotos y, en las ofertas permanentes, días y horas. A las fotos se les quita la
ubicación GPS y otros datos ocultos antes de guardarlas.</li>
<li><b>Tus intercambios:</b> lazos, aceptaciones, códigos de cumplimiento, reseñas, mensajes de cada intercambio, de las mingas,
mensajes directos y tu conversación con Moderación.</li>
<li><b>Delivery:</b> direcciones y puntos del mapa de recogida y entrega del pedido; si lo indicas, quién entrega y quién recibe la
encomienda (personas de Ayni), y una foto tuya, si la das, para que quien reparte sepa a quién le lleva (si no, ve tu foto de perfil).
Si repartes: tu placa y una foto de tu cara, que ven las personas del delivery para reconocerte.</li>
<li><b>Tu ubicación en el momento:</b> solo si la das con tu permiso, para calcular el tiempo de un delivery o compartir un punto de
encuentro. Para el tiempo del delivery no la guardamos: solo guardamos los minutos calculados. Un punto de encuentro que envías
queda guardado como mensaje en ese chat.</li>
<li><b>Datos técnicos:</b> una cookie de sesión para que no tengas que entrar cada vez y, si activas los avisos, la dirección de
avisos de tu navegador. No usamos cookies de publicidad ni de rastreo.</li>
</ul>
<p>Usamos estos datos <b>solo</b> para que el trueque funcione: emparejar ofertas y deseos, armar lazos, coordinar entregas y
deliveries, mostrar la Feria, cuidar a la comunidad (moderación) y mejorar Ayni. La base es tu consentimiento, que das al
aceptar esta política, y lo necesario para prestarte el servicio que pides.</p>

<h3>3. Decisiones automáticas</h3>
<p>Ayni usa algoritmos que deciden de forma automática: con quién te emparejamos, quién recibe cuando varias personas quieren lo
mismo (ecuaciones de Lotka-Volterra), tu capacidad de trueque y si puedes proponer un par nuevo. También usamos modelos de
inteligencia artificial, que corren en el propio servidor de Ayni, para comparar textos y para detectar desnudos en fotos. Puedes ver
los duelos que te involucraron en Yo → Transparencia, y tienes derecho a pedir que una persona de Moderación revise una decisión
automática que te afecte: escríbele a Moderación en Mensajes.</p>

<h3>4. Quién ve tus datos</h3>
<ul>
<li>Las demás personas ven tu perfil público, tus ofertas y deseos (en «Se busca» sin tu nombre) y las reseñas.</li>
<li>Con quien intercambias ve lo necesario para coordinar: tu nombre, los mensajes del intercambio y el punto de encuentro.</li>
<li>En un delivery, quien lo pidió, quien entrega y quien recibe la encomienda ven lo mismo: el mapa, los tiempos y a quien reparte
(su nombre, su foto y su placa). Quien reparte ve a esas personas (nombre, foto y su papel) y puede escribirles. Las tres personas
tienen un chat del delivery que quien reparte no ve.</li>
<li>Moderación (personas voluntarias de la comunidad) puede ver lo reportado, las pruebas que envíes y tu conversación con Moderación.</li>
<li><b>No vendemos ni regalamos tus datos a nadie.</b> Ayni no usa servicios externos que reciban tus datos, salvo: el servicio
de avisos de tu navegador (Google, Mozilla o Apple), si activas los avisos, que solo recibe el aviso cifrado; los mapas de
OpenStreetMap, que tu navegador descarga directamente; Google Maps, solo si tú tocas «Abrir en Google Maps»; y el servicio de correo que use
Ayni para enviar los correos de confirmación y de cambio de clave (por ahora, una cuenta de Gmail de Ayni), que recibe solo tu
dirección y ese correo, si diste tu correo.</li>
<li>Entregaremos datos a una autoridad solo si una orden legal válida lo exige.</li>
</ul>

<h3>5. Cuánto tiempo los guardamos</h3>
<p>Mientras tengas tu cuenta. Los intercambios ya hechos se conservan para que la capacidad de trueque y el historial de la red
sigan siendo correctos. Si eliminas tu cuenta, borramos tu perfil, fotos y contacto; en los registros de intercambios ya hechos tu
nombre se reemplaza por un texto anónimo.</p>

<h3>6. Tus derechos</h3>
<p>De acuerdo con la Ley Orgánica de Protección de Datos Personales del Ecuador (LOPDP, 2021) y su Reglamento, puedes pedir
<b>acceso</b> a tus datos, su <b>rectificación y actualización</b>, su <b>eliminación</b>, <b>oponerte</b> a un tratamiento,
la <b>portabilidad</b> de tus datos, la <b>suspensión</b> del tratamiento y <b>no ser objeto de decisiones basadas solo en
valoraciones automatizadas</b> (ver punto 3). Escríbenos al contacto del punto 1; te responderemos en el plazo que fija la ley.
Si no estás conforme, puedes acudir a la Superintendencia de Protección de Datos Personales.</p>

<h3>7. Solo personas mayores de edad</h3>
<p>Ayni es <b>solo para personas mayores de edad (18 años o más)</b>. Al registrarte declaras que tienes 18 años o más. Si
Moderación sabe que una cuenta es de una persona menor de edad, la elimina, junto con sus datos. Si conoces un caso, repórtalo.</p>

<h3>8. Normas de la comunidad</h3>
<ul>
<li>Está <b>prohibido de forma tajante</b> cualquier contenido, oferta o pedido que invoque, exhiba o incite al sexo con menores
de edad, a la trata de personas o al tráfico de drogas. Se elimina de inmediato, se expulsa a la persona y, cuando corresponde, se
informa a las autoridades. Aquí se cuida en especial a las niñas, niños y adolescentes.</li>
<li>Tampoco se permite: armas, desnudos o contenido sexual, racismo, fascismo, odio, acoso, estafas ni nada ilegal.</li>
<li>En Ayni no se usa dinero: no se puede vender, cobrar ni pedir pagos.</li>
<li>Se cumple la palabra: lo que ofreces, lo das. Quien recibe da su código de 4 dígitos a quien le entregó, y quien pidió un
delivery (o quien recibe la encomienda) da el código del delivery a quien repartió.</li>
</ul>

<h3>9. Reglas del trueque</h3>
<ul>
<li><b>El par:</b> cada oferta va unida a un deseo. No se puede eliminar solo la oferta o solo el deseo; mientras tu deseo no se
haya satisfecho, puedes eliminar el par. Si ya recibiste, solo puedes editar la oferta.</li>
<li><b>Requisito mínimo:</b> por cada dos pares tienes que haber cumplido al menos una de sus ofertas (que se haya registrado su
código). Con dos pares abiertos sin ninguna oferta cumplida no puedes proponer otro par por ningún medio. Si no puedes cumplir
una oferta, edítala por algo que sí puedas dar.</li>
<li><b>Ofertas permanentes:</b> se renuevan solas durante un mes cada vez que las cumples. Cada renovación compite como una
oferta nueva. Al terminar el mes te preguntamos si quieres renovarla.</li>
<li><b>Lazos posibles:</b> hay dos días para aceptarlos (un día, si incluyen una oferta permanente). Si no, se busca a otras personas.</li>
</ul>

<h3>10. Moderación y sanciones</h3>
<p>Moderación revisa los reportes y las pruebas. Si quien entregó no recibió el código, puede reportarlo y, con pruebas
suficientes, Moderación le da un código válido. Si quien pidió un delivery no da su código 12 horas después de la entrega,
recibe un mensaje automático para darlo o explicar por qué.
Según la gravedad, Moderación puede retirar contenido, penalizar con <b>1 o 2 meses sin poder proponer pares</b>, o
<b>expulsar de Ayni para siempre</b>; en ese caso se elimina la cuenta y en los historiales se verá «Usuario bloqueado por
atentar contra las normas de la comunidad». Una penalización puede reevaluarse a tu pedido una sola vez, respondiendo en tu
conversación con Moderación.</p>

<h3>11. Responsabilidad</h3>
<p>Ayni es una herramienta para que la comunidad se organice. Los intercambios se acuerdan y se hacen entre las personas, que son
responsables de lo que ofrecen, de su calidad y de su seguridad. Encuéntrense en lugares seguros y públicos cuando no se conozcan.
Ayni no garantiza que todo intercambio se concrete y no responde por daños derivados de un intercambio, salvo lo que la ley
disponga. El servicio puede cambiar, pausarse o tener errores; avísanos en «Mejoremos Ayni juntos».</p>

<h3>12. Ley aplicable</h3>
<p>Estos términos se rigen por las leyes de la República del Ecuador.</p>

<h3>13. Cómo se aceptan</h3>
<p>Al marcar la casilla «Tengo 18 años o más y acepto la política de privacidad y los términos de uso» declaras que eres mayor de
edad y aceptas este texto. Es todo: no hay que firmar, escribir tu nombre ni enviar documentos.</p>
`;
