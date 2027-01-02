/**
 * Tezca's privacy notice and the short texts under its forms.
 *
 * The owner approved the Spanish word for word, and a test holds its hash
 * (`__tests__/lib/privacy-notice.test.ts`). A change of wording goes back to
 * them first, and gets a new version and a new date.
 */

export const PRIVACY_NOTICE_VERSION = 'tezca-aviso/1.1';
/** The day it is published. Set it in the pull request that publishes it. */
export const PRIVACY_NOTICE_DATE = '2027-01-02';
export const PRIVACY_MAILBOX = 'privacy@madfam.io';
/** How the texts name the full notice. On screen it is a link to it. */
export const PRIVACY_NOTICE_ADDRESS = 'tezca.mx/privacidad';

export type NoticeLang = 'es' | 'en';
export interface NoticeItem {
  lead?: string;
  text: string;
}
export type NoticeBlock = { text: string } | { items: NoticeItem[] };
export interface NoticeSection {
  title: string;
  blocks: NoticeBlock[];
}
export type FormNoticeKind = 'newsletter' | 'interest' | 'contribution' | 'account';

export const PRIVACY_NOTICE: Record<NoticeLang, NoticeSection[]> = {
  es: [
    {
      title: 'Quién responde por sus datos',
      blocks: [
        { text: 'Innovaciones MADFAM, S.A.S. de C.V. («MADFAM») opera Tezca y responde por los datos de este aviso. Su domicilio está en Cuernavaca, Morelos, México. Para cualquier asunto sobre sus datos, escriba al departamento de datos personales de MADFAM: privacy@madfam.io.' },
      ],
    },
    {
      title: 'Qué datos usamos',
      blocks: [
        { text: 'Puede buscar y leer las leyes sin cuenta y sin darnos su nombre ni su correo.' },
        {
          items: [
            { lead: 'Si abre una cuenta:', text: 'nombre, apellidos, correo y contraseña. La cuenta la administra Janua, el servicio de acceso de MADFAM.' },
            { lead: 'Si usa su cuenta:', text: 'las notas que escribe en los artículos, sus leyes favoritas, las alertas que pide y los avisos que le mostramos.' },
            { lead: 'Si crea una clave para usar nuestra API:', text: 'el nombre que le pone, su correo, su plan, qué consulta con ella y cuándo, y, si pide avisos automáticos, la dirección web a la que los enviamos.' },
            { lead: 'Si contrata un plan:', text: 'qué plan, la referencia de su suscripción y sus fechas. El pago se hace en Dhanam, el servicio de cobro de MADFAM, que recibe de Tezca el identificador de su cuenta y el plan que eligió. Tezca no recibe ni guarda los datos de su tarjeta.' },
            { lead: 'Si deja su correo para recibir el boletín:', text: 'su correo y, si llegó por una campaña, cuál fue.' },
            { lead: 'Si pide que le avisemos de una función:', text: 'su correo, la función, para qué la usaría, lo que nos cuente, la página donde lo pidió y, si inició sesión, su cuenta.' },
            { lead: 'Si nos envía datos o se ofrece como especialista:', text: 'nombre, correo, institución, especialidad, su mensaje, el enlace que nos comparta y cómo prefiere que le contactemos.' },
            { lead: 'Si busca:', text: 'las palabras que escribe, los filtros, cuántos resultados hubo y la fecha. En ese registro no ponemos su nombre, su cuenta ni su dirección IP. No escriba datos personales en el buscador.' },
            { lead: 'Si descarga una ley:', text: 'qué ley, en qué formato, la fecha, su dirección IP y, si inició sesión, su cuenta.' },
            { lead: 'Si visita el sitio:', text: 'lo que explica la sección 4. Además, cada consulta que el sitio hace por usted, con las palabras que busca, queda en un registro técnico. Ese registro está programado para borrarse solo, y sus copias de respaldo pueden guardarse alrededor de una semana. Nuestro proveedor de red recibe su dirección IP y la descripción de su navegador para entregarle el sitio. Tezca usa esa dirección para aplicar los límites de consulta.' },
            { lead: 'Si nos pide algo sobre sus datos:', text: 'lo que nos envíe para atenderle, incluido el documento que acredite su identidad.' },
          ],
        },
        { text: 'De las consultas anteriores al 31 de diciembre de 2026 también guardamos la dirección IP de la conexión y, en las búsquedas, un código calculado a partir de ella.' },
        { text: 'Las leyes, las sentencias y los demás documentos que publicamos vienen de fuentes públicas oficiales y pueden nombrar a personas. Si uno contiene un dato de usted que no debería verse, escriba a privacy@madfam.io.' },
        { text: 'No le pedimos datos sensibles, como los de salud, religión u origen étnico. No los escriba en sus notas ni en sus mensajes.' },
      ],
    },
    {
      title: 'Para qué los usamos',
      blocks: [
        { text: 'Usos necesarios. No requieren su consentimiento:' },
        {
          items: [
            { text: 'abrir su cuenta, mantenerla y guardar sus notas y alertas;' },
            { text: 'activar el plan que contrate y aplicar los límites de consulta y descarga;' },
            { text: 'responderle y revisar lo que nos envió;' },
            { text: 'proteger el sitio contra abusos y corregir fallas;' },
            { text: 'atender las solicitudes sobre sus datos.' },
          ],
        },
        { text: 'Usos opcionales. Puede decir que no, y todo lo demás funciona igual:' },
        {
          items: [
            { text: 'Enviarle el boletín, o avisarle cuando esté lista la función que pidió. Solo lo hacemos si nos deja su correo para eso. Para dejar de recibirlos, escriba «BAJA» a privacy@madfam.io.' },
            { text: 'Saber qué se busca y qué páginas se visitan, para mejorar Tezca. Las búsquedas se guardan sin su nombre ni su cuenta. La sección 4 dice cómo evitar que se cuenten sus visitas.' },
          ],
        },
      ],
    },
    {
      title: 'Cómo se cuentan las visitas',
      blocks: [
        { text: 'Nuestro proveedor de red mide las visitas con Cloudflare Web Analytics. Registra las páginas que usted abre, el sitio del que viene, su país, su navegador, su sistema, su tipo de dispositivo y los tiempos de carga. Según Cloudflare, no usa cookies ni el almacenamiento de su navegador.' },
        { text: 'Tezca todavía no tiene un botón para apagar esta medición. Puede evitarla con un bloqueador de contenido en su navegador; el sitio funciona igual.' },
        { text: 'También contamos las visitas con Umami, un programa que operamos nosotros mismos. No usa cookies ni guarda nada en su navegador. Registra la página que usted abre, el sitio del que viene, su país, su navegador, su sistema, su tipo de dispositivo, el tamaño de pantalla y el idioma. No registra lo que usted busca ni guarda su dirección IP. Los registros de cada visita se borran a los 90 días, y sus copias de respaldo pueden guardarse alrededor de un mes más. Para no ser contado, active «No rastrear» en su navegador.' },
      ],
    },
    {
      title: 'Con quién los compartimos',
      blocks: [
        { text: 'No vendemos sus datos. No los entregamos a terceros, salvo a una autoridad cuando la ley nos obliga. Si hiciera falta entregarlos a alguien más, se lo preguntaremos antes y podrá decir que no.' },
        { text: 'Janua y Dhanam son servicios de MADFAM. Usamos proveedores que tratan datos por encargo nuestro para alojar el sitio, proteger la red y guardar la información. Algunos están fuera de México.' },
      ],
    },
    {
      title: 'Sus derechos',
      blocks: [
        { text: 'Puede pedir ver sus datos, corregirlos, borrarlos u oponerse a que los usemos (derechos ARCO). También puede retirar un permiso que nos dio o pedir que limitemos el uso de sus datos. Es gratis.' },
        { text: 'Escriba a privacy@madfam.io con:' },
        {
          items: [
            { text: 'su nombre y un medio para responderle;' },
            { text: 'un documento que acredite su identidad, en el que puede tapar lo que no haga falta. Si alguien le representa, también el de esa persona y el poder: un instrumento público o una carta poder firmada ante dos testigos;' },
            { text: 'qué datos son y qué nos pide. Si es una corrección, agregue el documento que la respalde.' },
          ],
        },
        { text: 'Le respondemos por correo en 20 días hábiles como máximo. Si su solicitud procede, la cumplimos en los 15 días hábiles siguientes; si pidió ver sus datos, le enviamos una copia electrónica. Cada plazo puede ampliarse una sola vez, por el mismo tiempo, y le diremos la razón. Si la ley nos obliga a conservar algún dato, lo bloqueamos y le decimos hasta cuándo.' },
        { text: 'Si no está de acuerdo con la respuesta, tiene 15 días hábiles para acudir a la Secretaría Anticorrupción y Buen Gobierno. Si no le respondemos, puede acudir en cuanto venza el plazo.' },
      ],
    },
    {
      title: 'Lo que se guarda en su navegador',
      blocks: [
        { text: 'Guardamos su idioma, el tema claro u oscuro, el tamaño de letra, sus leyes favoritas, las últimas que abrió, las que eligió para comparar, los mensajes que ya cerró y su sesión, si entra a su cuenta. La lista de últimas leyes se queda en su navegador: no la recibimos. La de favoritas también, mientras no entre a su cuenta. Puede borrar todo esto desde la configuración de su navegador.' },
      ],
    },
    {
      title: 'Cambios a este aviso',
      blocks: [
        { text: 'Publicamos cada versión en esta página, con su número y su fecha. Si cambian los datos que usamos, para qué los usamos o a quién se los entregamos, lo publicamos aquí antes de empezar. Cuando la ley lo pida, le preguntaremos de nuevo.' },
      ],
    },
  ],
  en: [
    {
      title: 'Who is responsible for your data',
      blocks: [
        { text: 'Innovaciones MADFAM, S.A.S. de C.V. (“MADFAM”) operates Tezca and is responsible for the data in this notice. Its address is in Cuernavaca, Morelos, Mexico. For anything about your data, write to MADFAM\'s personal data department: privacy@madfam.io.' },
      ],
    },
    {
      title: 'What data we use',
      blocks: [
        { text: 'You can search and read the laws without an account and without giving us your name or your email.' },
        {
          items: [
            { lead: 'If you open an account:', text: 'first name, last name, email and password. The account is managed by Janua, MADFAM\'s sign-in service.' },
            { lead: 'If you use your account:', text: 'the notes you write on the articles, your favorite laws, the alerts you ask for and the notices we show you.' },
            { lead: 'If you create a key to use our API:', text: 'the name you give it, your email, your plan, what you look up with it and when, and, if you ask for automatic notices, the web address we send them to.' },
            { lead: 'If you buy a plan:', text: 'which plan, the reference of your subscription and its dates. The payment is made in Dhanam, MADFAM\'s billing service, which receives from Tezca the identifier of your account and the plan you chose. Tezca neither receives nor keeps your card details.' },
            { lead: 'If you leave your email to receive the newsletter:', text: 'your email and, if you came from a campaign, which one.' },
            { lead: 'If you ask us to tell you about a feature:', text: 'your email, the feature, what you would use it for, what you tell us, the page where you asked and, if you had signed in, your account.' },
            { lead: 'If you send us data or offer your help as a specialist:', text: 'name, email, institution, area of expertise, your message, the link you share with us and how you prefer to be contacted.' },
            { lead: 'If you search:', text: 'the words you type, the filters, how many results there were and the date. We do not put your name, your account or your IP address in that record. Do not type personal data in the search box.' },
            { lead: 'If you download a law:', text: 'which law, in which format, the date, your IP address and, if you had signed in, your account.' },
            { lead: 'If you visit the site:', text: 'what section 4 explains. Also, each request the site makes for you, with the words you search for, goes into a technical log. That log is set to delete itself, and its backup copies may be kept for about a week. Our network provider receives your IP address and your browser\'s description in order to deliver the site. Tezca uses that address to apply the request limits.' },
            { lead: 'If you ask us for something about your data:', text: 'what you send us so we can help you, including the document that proves your identity.' },
          ],
        },
        { text: 'From the requests made before December 31, 2026 we also keep the IP address of the connection and, for searches, a code calculated from it.' },
        { text: 'The laws, court decisions and other documents we publish come from official public sources and may name people. If one contains a piece of your data that should not be seen, write to privacy@madfam.io.' },
        { text: 'We don\'t ask you for sensitive data, such as health, religion or ethnic origin. Don\'t write it in your notes or your messages.' },
      ],
    },
    {
      title: 'What we use it for',
      blocks: [
        { text: 'Necessary uses. They don\'t require your consent:' },
        {
          items: [
            { text: 'to open your account, maintain it and keep your notes and alerts;' },
            { text: 'to activate the plan you buy and apply the limits on requests and downloads;' },
            { text: 'to reply to you and review what you sent us;' },
            { text: 'to protect the site against abuse and fix faults;' },
            { text: 'to handle requests about your data.' },
          ],
        },
        { text: 'Optional uses. You can say no, and everything else works the same:' },
        {
          items: [
            { text: 'Sending you the newsletter, or telling you when the feature you asked for is ready. We only do it if you leave us your email for that. To stop receiving them, write “BAJA” (unsubscribe) to privacy@madfam.io.' },
            { text: 'Knowing what is searched for and which pages are visited, to improve Tezca. Searches are kept without your name or your account. Section 4 says how to keep your visits from being counted.' },
          ],
        },
      ],
    },
    {
      title: 'How visits are counted',
      blocks: [
        { text: 'Our network provider measures visits with Cloudflare Web Analytics. It records the pages you open, the site you come from, your country, your browser, your system, your type of device and the loading times. According to Cloudflare, it uses neither cookies nor your browser\'s storage.' },
        { text: 'Tezca does not have a button to turn this measurement off yet. You can avoid it with a content blocker in your browser; the site works the same.' },
        { text: 'We also count visits with Umami, a program that we run ourselves. It uses no cookies and stores nothing in your browser. It records the page you open, the site you come from, your country, your browser, your system, your type of device, the screen size and the language. It does not record what you search for, and it does not keep your IP address. The records of each visit are deleted after 90 days, and their backup copies may be kept for about one more month. To not be counted, turn on “Do Not Track” in your browser.' },
      ],
    },
    {
      title: 'Who we share it with',
      blocks: [
        { text: 'We don\'t sell your data. We don\'t give it to third parties, except to an authority when the law obliges us. If we ever needed to give it to anyone else, we will ask you first and you can say no.' },
        { text: 'Janua and Dhanam are MADFAM services. We use providers that process data on our behalf to host the site, protect the network and store the information. Some are outside Mexico.' },
      ],
    },
    {
      title: 'Your rights',
      blocks: [
        { text: 'You can ask to see your data, correct it, delete it or object to our using it (known in Mexico as ARCO rights). You can also withdraw a permission you gave us or ask us to limit the use of your data. It is free.' },
        { text: 'Write to privacy@madfam.io with:' },
        {
          items: [
            { text: 'your name and a way to reply to you;' },
            { text: 'a document that proves your identity, on which you can cover what is not needed. If someone represents you, theirs as well and the power of attorney: a public instrument or a letter of proxy signed before two witnesses;' },
            { text: 'which data it is and what you are asking us for. If it is a correction, add the document that supports it.' },
          ],
        },
        { text: 'We reply by email within 20 working days at most. If your request is granted, we carry it out within the following 15 working days; if you asked to see your data, we send you an electronic copy. Each period can be extended only once, by the same length of time, and we will tell you the reason. If the law obliges us to keep some data, we block it and tell you until when.' },
        { text: 'If you disagree with the reply, you have 15 working days to go to the Secretaría Anticorrupción y Buen Gobierno, Mexico\'s data protection authority. If we don\'t reply to you, you can go as soon as the period ends.' },
      ],
    },
    {
      title: 'What is stored in your browser',
      blocks: [
        { text: 'We store your language, the light or dark theme, the text size, your favorite laws, the last ones you opened, the ones you chose to compare, the messages you have closed and your session, if you sign in to your account. The list of last laws stays in your browser: we don\'t receive it. So does the list of favorites, while you are not signed in. You can delete all of this in your browser\'s settings.' },
      ],
    },
    {
      title: 'Changes to this notice',
      blocks: [
        { text: 'We publish each version on this page, with its number and its date. If the data we use, what we use it for or who we give it to changes, we publish it here before we start. When the law requires it, we will ask you again.' },
      ],
    },
  ],
};

export const FORM_NOTICES: Record<NoticeLang, Record<FormNoticeKind, string>> = {
  es: {
    newsletter: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, México) usa su correo para enviarle el boletín de Tezca. Para dejar de recibirlo, escriba «BAJA» a privacy@madfam.io. Aviso completo: tezca.mx/privacidad.',
    interest: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, México) usa su correo para avisarle cuando esta función esté lista, y lo que nos cuente para decidir qué construir. Para corregir o borrar sus datos, o limitar su uso, escriba a privacy@madfam.io. Aviso completo: tezca.mx/privacidad.',
    contribution: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, México) usa los datos de este formulario para revisar lo que envía y responderle. Para corregirlos, borrarlos o limitar su uso, escriba a privacy@madfam.io. Aviso completo: tezca.mx/privacidad.',
    account: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, México) usa estos datos para abrir y mantener su cuenta. Para corregirlos, borrarlos o limitar su uso, escriba a privacy@madfam.io. Aviso completo: tezca.mx/privacidad.',
  },
  en: {
    newsletter: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, Mexico) uses your email to send you Tezca\'s newsletter. To stop receiving it, write “BAJA” (unsubscribe) to privacy@madfam.io. Full notice: tezca.mx/privacidad.',
    interest: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, Mexico) uses your email to tell you when this feature is ready, and what you tell us to decide what to build. To correct or delete your data, or limit its use, write to privacy@madfam.io. Full notice: tezca.mx/privacidad.',
    contribution: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, Mexico) uses the information in this form to review what you send and reply to you. To correct or delete your data, or limit its use, write to privacy@madfam.io. Full notice: tezca.mx/privacidad.',
    account: 'Innovaciones MADFAM, S.A.S. de C.V. (Cuernavaca, Morelos, Mexico) uses this information to open and maintain your account. To correct or delete your data, or limit its use, write to privacy@madfam.io. Full notice: tezca.mx/privacidad.',
  },
};
