from __future__ import annotations

import re
from functools import lru_cache

LANGUAGES = ("en", "fr", "es", "pt")

SAID: dict[str, tuple[str, str, str]] = {
    "Envoie le message": ("Sends the message", "Envía el mensaje", "Envia a mensagem"),
    "C'est envoyé.": ("It's sent.", "Enviado.", "Enviado."),
    "C'est envoyé à {name}.": ("It's sent to {name}.", "Enviado a {name}.", "Enviado para {name}."),
    "Le message est écrit, et je ne l'ai pas envoyé.": ("The message is written, and I did not send it.", "El mensaje está escrito y no lo envié.", "A mensagem está escrita e não a enviei."),
    "Je n'ai pas réussi à écrire ce message : rien n'est parti. Tu veux que je réessaie ?": (
        "I could not write this message: nothing was sent. Do you want me to try again?", "No pude escribir este mensaje: no se envió nada. ¿Quieres que lo intente otra vez?", "Não consegui escrever esta mensagem: nada foi enviado. Quer que eu tente de novo?",
    ),
    "Le message est parti, mais je n'ai pas pu finir le reste.": ("The message was sent, but I could not finish the rest.", "El mensaje se envió, pero no pude terminar el resto.", "A mensagem foi enviada, mas não consegui terminar o resto."),
    "Le message a quitté le champ, mais je ne l'ai pas retrouvé dans la conversation. Vérifie-le avant de le renvoyer.": (
        "The message left the field, but I did not find it in the conversation. Check it before sending it again.", "El mensaje salió del campo, pero no lo encontré en la conversación. Compruébalo antes de enviarlo otra vez.", "A mensagem saiu do campo, mas não a encontrei na conversa. Confira antes de enviar de novo.",
    ),
    "La messagerie n'est pas encore reliée à SSME, donc je n'ai rien écrit. Redemande-le-moi quand tu veux la relier.": (
        "The messenger is not linked to SSME yet, so I wrote nothing. Ask me again when you want to link it.", "La mensajería aún no está vinculada a SSME, así que no escribí nada. Pídemelo otra vez cuando quieras vincularla.", "O mensageiro ainda não está ligado ao SSME, então não escrevi nada. Peça de novo quando quiser ligá-lo.",
    ),
    "Cette messagerie n'est pas encore reliée à SSME. Ouvre la vue du miroir et connecte-toi : pour WhatsApp, scanne le code avec ton téléphone, dans Appareils connectés.": (
        "This messenger is not linked to SSME yet. Open the mirror view and sign in: for WhatsApp, scan the code with your phone, in Linked devices.",
        "Esta mensajería aún no está vinculada a SSME. Abre la vista del espejo e inicia sesión: para WhatsApp, escanea el código con tu teléfono, en Dispositivos vinculados.",
        "Este mensageiro ainda não está ligado ao SSME. Abra a vista do espelho e entre: para o WhatsApp, escaneie o código com o telefone, em Aparelhos conectados.",
    ),
    "Je n'ai rien créé : ce que montre l'application y était déjà.": (
        "I made nothing: what the application shows was already there.", "No creé nada: lo que muestra la aplicación ya estaba ahí.", "Não criei nada: o que o aplicativo mostra já estava lá.",
    ),
    "Regarde l'état du Mac": ("Looks at the state of the Mac", "Mira el estado del Mac", "Olha o estado do Mac"),
    "Change le fond d'écran": ("Changes the wallpaper", "Cambia el fondo de pantalla", "Troca o papel de parede"),
    "Capture l'écran": ("Takes a picture of the screen", "Captura la pantalla", "Captura a tela"),
    "Enregistre l'écran": ("Records the screen", "Graba la pantalla", "Grava a tela"),
    "S'occupe du Bluetooth": ("Takes care of Bluetooth", "Se ocupa del Bluetooth", "Cuida do Bluetooth"),
    "Regarde ce que le Mac consomme": ("Looks at what the Mac consumes", "Mira lo que consume el Mac", "Olha o que o Mac consome"),
    "Règle le volume": ("Sets the volume", "Ajusta el volumen", "Ajusta o volume"),
    "Installe {target}": ("Installs {target}", "Instala {target}", "Instala {target}"),
    "Déplace {target}": ("Moves {target}", "Mueve {target}", "Move {target}"),
    "Met {target} à la Corbeille": ("Puts {target} in the Trash", "Pone {target} en la Papelera", "Põe {target} no Lixo"),
    "Ouvre une page des Réglages": ("Opens a page of the Settings", "Abre una página de Ajustes", "Abre uma página dos Ajustes"),
    "Attend que le Mac soit déverrouillé": ("Waits until the Mac is unlocked", "Espera a que se desbloquee el Mac", "Espera que o Mac seja desbloqueado"),
    "Regarde les applications installées": ("Looks at the installed applications", "Mira las aplicaciones instaladas", "Olha os aplicativos instalados"),
    "Regarde quelles fenêtres tu as ouvertes": ("Looks at which windows you have open", "Mira qué ventanas tienes abiertas", "Olha quais janelas você tem abertas"),
    "Regarde ta fenêtre {app}, sans y toucher": ("Looks at your {app} window, without touching it", "Mira tu ventana de {app}, sin tocarla", "Olha sua janela do {app}, sem tocar nela"),
    "Ouvre Réglages, Accessibilité": ("Opens Settings, Accessibility", "Abre Ajustes, Accesibilidad", "Abre Ajustes, Acessibilidade"),
    "Regarde ton écran, sans rien envoyer hors du Mac": ("Looks at your screen, sending nothing out of the Mac", "Mira tu pantalla, sin enviar nada fuera del Mac", "Olha sua tela, sem enviar nada para fora do Mac"),
    "Fait un calcul": ("Works something out", "Hace un cálculo", "Faz um cálculo"),
    "Fait défiler {app}": ("Scrolls {app}", "Desplaza {app}", "Rola {app}"),
    "Ouvre {app}": ("Opens {app}", "Abre {app}", "Abre {app}"),
    "Regarde {app}": ("Looks at {app}", "Mira {app}", "Olha {app}"),
    "Appuie sur {app}": ("Presses {app}", "Pulsa {app}", "Aperta {app}"),
    "Remplit le tableau dans {app}": ("Fills the table in {app}", "Rellena la tabla en {app}", "Preenche a tabela em {app}"),
    "Ouvre {app} dans ton navigateur": ("Opens {app} in your browser", "Abre {app} en tu navegador", "Abre {app} no seu navegador"),
    "La Corbeille est ouverte sur ton écran.": ("The Trash is open on your screen.", "La Papelera está abierta en tu pantalla.", "A Lixeira está aberta na sua tela."),
    "La Corbeille est ouverte dans mon miroir.": ("The Trash is open in my mirror.", "La Papelera está abierta en mi espejo.", "A Lixeira está aberta no meu espelho."),
    "Le dossier « {what} » est ouvert sur ton écran.": ("The folder “{what}” is open on your screen.", "La carpeta «{what}» está abierta en tu pantalla.", "A pasta “{what}” está aberta na sua tela."),
    "Le dossier « {what} » est ouvert dans mon miroir.": ("The folder “{what}” is open in my mirror.", "La carpeta «{what}» está abierta en mi espejo.", "A pasta “{what}” está aberta no meu espelho."),
    "Je n'ai pas pu ouvrir la Corbeille dans mon miroir. Dis « montre-moi » et je l'ouvre sur ton écran.": ("I could not open the Trash in my mirror. Say “show me” and I open it on your screen.", "No pude abrir la Papelera en mi espejo. Di «muéstrame» y la abro en tu pantalla.", "Não consegui abrir a Lixeira no meu espelho. Diga “mostre-me” e eu abro na sua tela."),
    "Je n'ai pas pu ouvrir le dossier « {what} » dans mon miroir. Dis « montre-moi » et je l'ouvre sur ton écran.": ("I could not open the folder “{what}” in my mirror. Say “show me” and I open it on your screen.", "No pude abrir la carpeta «{what}» en mi espejo. Di «muéstrame» y la abro en tu pantalla.", "Não consegui abrir a pasta “{what}” no meu espelho. Diga “mostre-me” e eu abro na sua tela."),
    "« {what} » est sur ton écran.": ("“{what}” is on your screen.", "«{what}» está en tu pantalla.", "“{what}” está na sua tela."),
    "Je n'ai pas pu poser « {what} » sur ton écran.": ("I could not bring “{what}” to your screen.", "No pude poner «{what}» en tu pantalla.", "Não consegui pôr “{what}” na sua tela."),
    "Il me faut une clé de modèle pour ce travail : le petit modèle de ton Mac ne sait que lire et remplir des pages simples. Ajoute une clé avec : ./ssme key nvidia --window": (
        "I need a model key for this work: the small model of your Mac can only read and fill simple pages. Add a key with: ./ssme key nvidia --window",
        "Necesito una clave de modelo para este trabajo: el pequeño modelo de tu Mac solo sabe leer y rellenar páginas simples. Añade una clave con: ./ssme key nvidia --window",
        "Preciso de uma chave de modelo para este trabalho: o pequeno modelo do seu Mac só sabe ler e preencher páginas simples. Adicione uma chave com: ./ssme key nvidia --window",
    ),
    "Change « {what} »": ("Changes “{what}”", "Cambia «{what}»", "Muda “{what}”"),
    "Ouvre « {what} » dans mon miroir": ("Opens “{what}” in my mirror", "Abre «{what}» en mi espejo", "Abre “{what}” no meu espelho"),
    "{app} s'ouvre dans ton navigateur.": ("{app} is opening in your browser.", "{app} se abre en tu navegador.", "{app} está abrindo no seu navegador."),
    "Ton navigateur n'a pas voulu ouvrir {app}.": ("Your browser did not open {app}.", "Tu navegador no quiso abrir {app}.", "Seu navegador não abriu {app}."),
    "Demande ton empreinte pour le code de {app}": ("Asks for your fingerprint for the code of {app}", "Pide tu huella para el código de {app}", "Pede sua digital para o código de {app}"),
    "Explique : {what}": ("Explains: {what}", "Explica: {what}", "Explica: {what}"),
    "Clique dans ta fenêtre {app}": ("Clicks in your {app} window", "Hace clic en tu ventana de {app}", "Clica na sua janela do {app}"),
    "Clique dans {app}": ("Clicks in {app}", "Hace clic en {app}", "Clica em {app}"),
    "Glisse dans {app}": ("Drags in {app}", "Arrastra en {app}", "Arrasta em {app}"),
    "Choisit dans {app}": ("Chooses in {app}", "Elige en {app}", "Escolhe em {app}"),
    "Écrit dans {app}": ("Writes in {app}", "Escribe en {app}", "Escreve em {app}"),
    "Tape dans {app}": ("Types in {app}", "Teclea en {app}", "Digita em {app}"),
    "Ferme {app}": ("Closes {app}", "Cierra {app}", "Fecha {app}"),
    "Cherche « {what} » dans tes dossiers": ("Looks for “{what}” in your folders", "Busca «{what}» en tus carpetas", "Procura “{what}” nas suas pastas"),
    "Crée le dossier « {what} »": ("Makes the folder “{what}”", "Crea la carpeta «{what}»", "Cria a pasta “{what}”"),
    "Déplace « {what} » vers « {where} »": ("Moves “{what}” to “{where}”", "Mueve «{what}» a «{where}»", "Move “{what}” para “{where}”"),
    "Copie « {what} » vers « {where} »": ("Copies “{what}” to “{where}”", "Copia «{what}» a «{where}»", "Copia “{what}” para “{where}”"),
    "Met « {what} » à la corbeille": ("Puts “{what}” in the Trash", "Pone «{what}» en la Papelera", "Põe “{what}” no Lixo"),
    "Ouvre « {what} » sur ton écran": ("Opens “{what}” on your screen", "Abre «{what}» en tu pantalla", "Abre “{what}” na sua tela"),
    "Écrit « {what} » dans « {where} »": ("Writes “{what}” in “{where}”", "Escribe «{what}» en «{where}»", "Escreve “{what}” em “{where}”"),
    "Écrit « {what} »": ("Writes “{what}”", "Escribe «{what}»", "Escreve “{what}”"),
    "Lit « {what} »": ("Reads “{what}”", "Lee «{what}»", "Lê “{what}”"),
    "Coche « {what} »": ("Ticks “{what}”", "Marca «{what}»", "Marca “{what}”"),
    "Décoche « {what} »": ("Unticks “{what}”", "Desmarca «{what}»", "Desmarca “{what}”"),
    "Laisse décoché « {what} »": ("Leaves “{what}” unticked", "Deja sin marcar «{what}»", "Deixa “{what}” desmarcado"),
    "Clique sur « {what} »": ("Clicks “{what}”", "Hace clic en «{what}»", "Clica em “{what}”"),
    "Clique à {x},{y}": ("Clicks at {x},{y}", "Hace clic en {x},{y}", "Clica em {x},{y}"),
    "Suit la page pendant {seconds} s": ("Follows the page for {seconds} s", "Sigue la página durante {seconds} s", "Acompanha a página por {seconds} s"),
    "Regarde la page": ("Looks at the page", "Mira la página", "Olha a página"),
    "Regarde « {what} »": ("Looks at “{what}”", "Mira «{what}»", "Olha “{what}”"),
    "Relève toute la liste, page après page": ("Collects the whole list, page after page", "Recoge toda la lista, página a página", "Coleta toda a lista, página por página"),
    "Écrit un programme pour trouver la solution": ("Writes a program to find the solution", "Escribe un programa para hallar la solución", "Escreve um programa para achar a solução"),
    "Écrit les règles du jeu et les vérifie": ("Writes the rules of the game and checks them", "Escribe las reglas del juego y las comprueba", "Escreve as regras do jogo e as verifica"),
    "Enregistre la page dans « {what} »": ("Saves the page as “{what}”", "Guarda la página en «{what}»", "Salva a página em “{what}”"),
    "Joint {what}": ("Attaches {what}", "Adjunta {what}", "Anexa {what}"),
    "Annule le dernier changement de fichiers": ("Undoes the last change to files", "Deshace el último cambio de archivos", "Desfaz a última mudança de arquivos"),
    "Attend son tour": ("Waiting for its turn", "Espera su turno", "Aguarda sua vez"),
    "Réfléchit": ("Thinking", "Pensando", "Pensando"),
    "Vérifie": ("Checking", "Comprobando", "Verificando"),
    "En pause": ("Paused", "En pausa", "Em pausa"),
    "Arrêté": ("Stopped", "Detenido", "Parado"),
    "Il me manque la clé du modèle. {rest}": ("The key of the model is missing. Install it with “ssme key”, then say “resume”.", "Falta la clave del modelo. Instálala con «ssme key» y di «reanuda».", "Falta a chave do modelo. Instale-a com “ssme key” e diga “retome”."),
    "Le modèle refuse la clé installée. {rest}": ("The model refuses the installed key. Check it with “ssme key”: your work is paused, and I go on by myself as soon as it works.", "El modelo rechaza la clave instalada. Compruébala con «ssme key»: tu trabajo está en pausa y sigo solo en cuanto funcione.", "O modelo recusa a chave instalada. Verifique com “ssme key”: seu trabalho está em pausa e continuo sozinho assim que funcionar."),
    "Le modèle est en panne. {rest}": ("The model is down. Say “resume” in a moment.", "El modelo está averiado. Di «reanuda» en un momento.", "O modelo está fora do ar. Diga “retome” em um instante."),
    "Je n'ouvre pas {app} avec la clé d'essai NVIDIA : {rest}": ("I don't open {app} with the NVIDIA trial key: your messages would pass through them, and their terms forbid it. I need a key from another provider.", "No abro {app} con la clave de prueba de NVIDIA: tus mensajes pasarían por ellos y sus condiciones lo prohíben. Necesito la clave de otro proveedor.", "Não abro {app} com a chave de teste da NVIDIA: suas mensagens passariam por eles, e os termos proíbem. Preciso da chave de outro provedor."),
    "Se prépare": ("Getting ready", "Se prepara", "Preparando-se"),
    "Comprend ta demande": ("Understanding what you want", "Entiende tu petición", "Entendendo seu pedido"),
    "Au travail": ("Working", "Trabajando", "Trabalhando"),
    "D'accord.": ("All right.", "De acuerdo.", "Está bem."),
    "D'accord, je m'en occupe.": ("All right, I'm on it.", "De acuerdo, me ocupo.", "Está bem, eu cuido disso."),
    "Je suis prêt.": ("I'm ready.", "Estoy listo.", "Estou pronto."),
    "Avec plaisir.": ("My pleasure.", "Con mucho gusto.", "Com prazer."),
    "Je n'en suis pas sûr. Tu veux que je cherche ?": ("I'm not sure. Do you want me to look it up?", "No estoy seguro. ¿Quieres que lo busque?", "Não tenho certeza. Quer que eu procure?"),
    "Cette page n'est plus ouverte dans le miroir.": ("This is no longer open on my screen.", "Esto ya no está abierto en mi pantalla.", "Isto não está mais aberto na minha tela."),
    "Rien n'est ouvert dans le miroir.": ("Nothing is open on my screen right now.", "No hay nada abierto en mi pantalla.", "Não há nada aberto na minha tela."),
    "Voilà, en plein écran.": ("Here it is, full screen.", "Aquí está, a pantalla completa.", "Pronto, em tela cheia."),
    "Je n'ai rien d'ouvert à te montrer.": ("I have nothing open to show you.", "No tengo nada abierto que mostrarte.", "Não tenho nada aberto para mostrar."),
    "C'est réduit.": ("It's smaller now.", "Está reducido.", "Está reduzido."),
    "Rien n'est affiché.": ("Nothing is on display.", "No hay nada a la vista.", "Nada está à mostra."),
    "C'est caché, je continue dans le miroir.": ("It's hidden. I go on working on my own screen.", "Está oculto, sigo en mi pantalla.", "Está oculto, continuo na minha tela."),
    "Dessin effacé.": ("The drawing is gone.", "Dibujo borrado.", "Desenho apagado."),
    "C'est dessiné.": ("It's drawn.", "Está dibujado.", "Está desenhado."),
    "Arrêt d'urgence actif. Dis « reprends » pour me réactiver.": ("The emergency stop is on. Say “resume” to wake me up.", "La parada de emergencia está activa. Di «reanuda» para reactivarme.", "A parada de emergência está ativa. Diga “retome” para me reativar."),
    "Arrêt d'urgence : plus aucune action ne part.": ("Emergency stop: nothing more goes out.", "Parada de emergencia: ya no sale ninguna acción.", "Parada de emergência: nenhuma ação sai mais."),
    "Rien n'est en cours, et il n'y a rien à annuler.": ("Nothing is in progress, and there is nothing to undo.", "No hay nada en curso ni nada que deshacer.", "Nada está em andamento e não há nada a desfazer."),
    "C'est annulé, tout est revenu comme avant.": ("It's undone. Everything is back as it was.", "Está deshecho, todo volvió a como estaba.", "Está desfeito, tudo voltou como antes."),
    "Je n'ai pas d'yeux sur ton écran pour l'instant.": ("I cannot see your screen right now.", "Ahora no puedo ver tu pantalla.", "Agora não consigo ver sua tela."),
    "Je n'arrive pas à voir ton écran.": ("I cannot manage to see your screen.", "No consigo ver tu pantalla.", "Não consigo ver sua tela."),
    "Je ne suis pas sûr d'avoir réussi.": ("I'm not sure I managed it.", "No estoy seguro de haberlo logrado.", "Não tenho certeza de ter conseguido."),
    "Je n'ai pas réussi. Tu veux que je réessaie ?": ("I did not manage it. Do you want me to try again?", "No lo logré. ¿Quieres que lo intente otra vez?", "Não consegui. Quer que eu tente de novo?"),
    "Je n'y arrive pas : je reste bloqué au même endroit. Tu veux que j'essaie autrement ?": ("I can't manage it: I stay stuck at the same place. Do you want me to try another way?", "No lo consigo: me quedo atascado en el mismo sitio. ¿Quieres que pruebe de otra forma?", "Não consigo: fico preso no mesmo lugar. Quer que eu tente de outro jeito?"),
    "Le modèle n'a plus de jetons. Je garde ton travail en pause et je reprends tout seul dès qu'ils reviennent.": ("The model has no tokens left. Your work is paused, and I go on by myself as soon as they are back.", "El modelo se quedó sin tokens. Tu trabajo está en pausa y sigo solo en cuanto vuelvan.", "O modelo ficou sem tokens. Seu trabalho está em pausa e eu continuo sozinho assim que voltarem."),
    "Je n'arrive pas à joindre le modèle. Je suis en pause, et je reprends tout seul dès qu'il répond.": ("I cannot reach the model. I'm paused, and I go on by myself as soon as it answers.", "No consigo contactar con el modelo. Estoy en pausa y sigo solo en cuanto responda.", "Não consigo falar com o modelo. Estou em pausa e continuo sozinho assim que ele responder."),
    "Le modèle est saturé. Je suis en pause, et je reprends tout seul dans un instant.": ("The model is overloaded. I'm paused, and I go on by myself in a moment.", "El modelo está saturado. Estoy en pausa y sigo solo en un momento.", "O modelo está sobrecarregado. Estou em pausa e continuo sozinho em um instante."),
    "Mes mains attendent un accord de ton Mac : Accessibilité. {rest}": ("My hands are waiting for one OK from your Mac: Accessibility. Click the button whenever you like and turn SSME on in the list, once. I go on by myself after that.", "Mis manos esperan un visto bueno de tu Mac: Accesibilidad. Haz clic en el botón cuando quieras y activa SSME en la lista, una sola vez. Después sigo solo.", "Minhas mãos esperam um OK do seu Mac: Acessibilidade. Clique no botão quando quiser e ative o SSME na lista, uma só vez. Depois continuo sozinho."),
    "Mes yeux attendent un accord de ton Mac : Enregistrement de l'écran. {rest}": ("My eyes are waiting for one OK from your Mac: Screen Recording. I only look at my own window. Click the button whenever you like and turn SSME on in the list, once. Meanwhile I go on without seeing.", "Mis ojos esperan un visto bueno de tu Mac: Grabación de pantalla. Solo miro mi propia ventana. Haz clic en el botón cuando quieras y activa SSME en la lista, una sola vez. Mientras tanto sigo sin ver.", "Meus olhos esperam um OK do seu Mac: Gravação de Tela. Só olho a minha própria janela. Clique no botão quando quiser e ative o SSME na lista, uma só vez. Enquanto isso continuo sem ver."),
    "Pour voir ton écran, il me faut un accord de ton Mac : {rest}": ("To see your screen I need one OK from your Mac: Screen Recording. Click the button, turn SSME on in the list, then ask me again.", "Para ver tu pantalla necesito un visto bueno de tu Mac: Grabación de pantalla. Haz clic en el botón, activa SSME en la lista y pídemelo otra vez.", "Para ver sua tela preciso de um OK do seu Mac: Gravação de Tela. Clique no botão, ative o SSME na lista e peça de novo."),
    "Éteindre le Bluetooth ? Un clavier, une souris ou un casque sans fil se couperont.": ("Turn Bluetooth off? A wireless keyboard, mouse or headset will disconnect.", "¿Apagar el Bluetooth? Un teclado, un ratón o unos auriculares inalámbricos se desconectarán.", "Desligar o Bluetooth? Um teclado, mouse ou fone sem fio vai se desconectar."),
    "Connecter {target} ?": ("Connect {target}?", "¿Conectar {target}?", "Conectar {target}?"),
    "Déconnecter {target} ?": ("Disconnect {target}?", "¿Desconectar {target}?", "Desconectar {target}?"),
    "Mettre l'application {target} à la Corbeille ? Tu pourras la remettre.": ("Put the application {target} in the Trash? You can put it back.", "¿Poner la aplicación {target} en la Papelera? Podrás recuperarla.", "Pôr o aplicativo {target} no Lixo? Você poderá recuperá-lo."),
    "Déplacer l'application {target} vers {where} ?": ("Move the application {target} to {where}?", "¿Mover la aplicación {target} a {where}?", "Mover o aplicativo {target} para {where}?"),
    "Installer {what}, fait par {who} ?": ("Install {what}, made by {who}?", "¿Instalar {what}, hecho por {who}?", "Instalar {what}, feito por {who}?"),
    "Mettre {what} à la corbeille": ("Put {what} in the Trash", "Poner {what} en la Papelera", "Pôr {what} no Lixo"),
    "Remplacer tout le contenu de {what}": ("Replace everything in {what}", "Reemplazar todo el contenido de {what}", "Substituir todo o conteúdo de {what}"),
    "Envoyer le fichier {what} à {where}": ("Send the file {what} to {where}", "Enviar el archivo {what} a {where}", "Enviar o arquivo {what} para {where}"),
    "« {what} » dans {app}": ("“{what}” in {app}", "«{what}» en {app}", "“{what}” em {app}"),
}


@lru_cache(maxsize=1)
def _shapes() -> list[tuple[re.Pattern[str], str]]:
    shapes = []
    for said in sorted(SAID, key=lambda s: (-len(re.sub(r"\{\w+\}", "", s)), s)):
        body = "".join(f"(?P<{part[1:-1]}>.+?)" if part.startswith("{") else re.escape(part) for part in re.split(r"(\{\w+\})", said) if part)
        shapes.append((re.compile(f"{body}$", re.S), said))
    return shapes


def told(french: str, language: str) -> str:
    if language == "fr" or not french:
        return french
    place = LANGUAGES.index(language) if language in LANGUAGES else 0
    index = {0: 0, 2: 1, 3: 2}.get(place, 0)
    for shape, said in _shapes():
        found = shape.match(french)
        if found:
            return SAID[said][index].format(**found.groupdict())
    return french
