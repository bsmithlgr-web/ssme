![SSME. Ton écran reste à toi, SSME travaille dans son reflet.](docs/banner_fr.png)

[English](README.md) | **Français**

# SSME

SSME utilise un ordinateur comme une personne : il voit les fenêtres, clique, écrit, enregistre des fichiers. Il travaille dans son propre monde invisible, donc ton écran, ta souris et l'application devant toi restent à toi.

C'est une paire de mains, pas un assistant. Tu dis ce que tu veux, par écrit ou à voix haute ; il le fait et te dit la vérité sur le résultat.

> **Premier aperçu, 0.9.** Construit et utilisé sur un seul Mac (Apple M3, 8 Go, macOS 27). Attends-toi à des ratés, et raconte-les-nous.

<p align="center"><img src="docs/demo_fr.gif" width="480" alt="Tu demandes un budget, SSME le fait dans son reflet, tu dis montre-moi, et le résultat arrive sur ton écran."></p>
<p align="center"><sub>Une illustration de l'idée, pas un enregistrement de l'écran.</sub></p>

## Ce qu'il fait

- **Navigateur.** Un Chromium caché avec son propre profil : pages, formulaires, tableaux, glisser-déposer, téléchargements.
- **Fichiers.** Word, Excel, PowerPoint, PDF, images, son, vidéo, dossiers, avec un retour en arrière pour chaque changement.
- **Applications du Mac.** Elles s'ouvrent sur un écran invisible à elles. SSME lit leurs boutons, y clique, y écrit, et enregistre ses propres documents.
- **Deux mondes.** « Fais ceci » se passe dans son monde invisible. « Montre-moi » amène le résultat sur ton écran : un document qu'il a fait, un dossier, la Corbeille, un dessin qui s'efface au moment que tu as dit.
- **Ton écran.** Il ne regarde tes fenêtres que si tu en parles. Pour cliquer dans l'une d'elles, il emprunte ta souris environ un dixième de seconde et la remet où elle était. Tu peux l'interdire dans le menu.
- **Un avatar** qui montre ce qui se passe, prend la couleur de l'application utilisée et s'habille selon le travail.

## Ce qu'il ne fera pas

- Cliquer dans une fenêtre de permission de macOS, taper un mot de passe ou changer un réglage de sécurité. Tu y réponds toi-même.
- Envoyer, payer, publier, appeler, supprimer ou accepter des conditions sans te demander, sauf si tu as demandé exactement cela.
- Effacer ou écraser quelque chose dans Notes, Calendrier, Contacts et les applications semblables sans avoir vu son nom d'abord.
- Résoudre un CAPTCHA ou cacher qu'il est un programme.

## Installer

Il te faut macOS 14 ou plus récent, Python 3.11 ou plus récent, les outils d'Apple en ligne de commande (`xcode-select --install`) et une clé de modèle.

```bash
git clone https://github.com/bsmithlgr-web/ssme.git ssme && cd ssme
./install.sh
./ssme key nvidia --window
bash scripts/launch_ssme.sh
```

Compte environ deux minutes et 900 Mo, surtout pour le navigateur invisible. La clé se tape dans une fenêtre de SSME et reste dans ton trousseau ; NVIDIA donne des clés d'essai gratuites sur [build.nvidia.com](https://build.nvidia.com). Sans clé, seul le petit modèle de la puce de ton Mac répond : assez pour lire une page simple, pas pour travailler sur des fichiers ou des applications.

À la première utilisation, macOS te demande deux accords. **Accessibilité** permet à SSME d'utiliser les applications. **Enregistrement de l'écran** lui permet de voir ses propres fenêtres ; sans cet accord, il travaille seulement avec la liste des boutons.

Depuis le terminal :

```bash
./ssme run "Fais depenses.xlsx sur le Bureau : loyer 900, repas 320, transport 75, avec un total"
./ssme status
./ssme update
```

## Modèles

| Fournisseur | État |
|---|---|
| NVIDIA, Nemotron 3.5 Super VL | utilisé pour tous les résultats ci-dessous |
| Anthropic, OpenAI | écrit, pas encore mesuré en vrai |

## Résultats mesurés

Chaque résultat a été ouvert et contrôlé par un autre programme ou à la main, jamais sur la parole de SSME. Le détail et les échecs sont dans [BENCHMARKS.md](BENCHMARKS.md), en anglais.

| Épreuve | Résultat |
|---|---|
| Fichiers, Word, Excel, formulaires et courriel sur des pages locales, 11 tâches | 11 réussies au dernier passage de chacune ; certaines ont demandé plusieurs versions de SSME |
| 104 tâches de bureau tirées d'OSWorld | 48 réussies. Ce n'est **pas** un score OSWorld : pas de machine virtuelle, le chemin du fichier est donné |
| Dix vrais sites | 8 réussis au dernier passage, de 7 à 9 sur cinq passages. L'un des dix demande une vérification humaine, que SSME ne contourne jamais |
| Sept tâches sur des sites de démonstration jamais vus | 7 sur 7 au premier passage, 102 s |
| 11 tâches dans le style des démonstrations publiques | 9 sur 11 au dernier passage complet ; les deux ratées ont été réparées et rejouées avec succès |
| Cinq montages vidéo : assembler, couper les silences, sous-titres, résumé, image animée | 1 sur 5 au départ ; chacun réussi à son dernier essai après réparations |
| 16 tâches de tous les jours choisies par l'auteur, dans des applications, sur le web, dans des fichiers et les réglages | 10 sur 16 du premier coup. Les 6 autres ont réussi après réparation de SSME, une affiche après plusieurs essais de plus et un itinéraire sur le web au lieu de Plans. En chemin, il a dit « fait » pour plusieurs travaux faux ou inachevés, comme un total et une distance faux ; le moteur vérifie maintenant ces cas |
| Numbers, écran allumé, surveillé toutes les 10 ms | un budget au total juste en 52 s, aucune fenêtre sur l'écran de la personne |
| « Montre-moi le budget et explique sa formule » | sur l'écran de la personne en 12 s, explication juste |
| Applications d'Apple | Notes, Numbers, TextEdit, Calculator et Keynote marchent. Pages écrit et enregistre le bon texte sur une page simple : il ne met pas en page une affiche. Calendrier et Rappels ne finissent pas encore leur tâche. Musique trouve une chanson, la lance et lit ses paroles, mais jouer un seul passage n'est pas prouvé. TV ouvre la fiche d'un film sur ton écran. Les autres restent à mesurer |

## Vie privée

- Le moteur tourne sur ton ordinateur et n'écoute que sur `127.0.0.1`. Pas de compte, pas de mesure d'usage.
- Ce que le modèle doit voir part chez le fournisseur que tu as choisi. Avec une clé d'essai NVIDIA, les applications personnelles ne lui montrent que le nom des boutons, les dates, les mots de ta demande et ce que SSME a écrit.
- Les clés restent dans le trousseau, jamais dans un fichier.
- `./ssme update` demande à GitHub le numéro de la dernière version et n'envoie rien sur toi. Il ne tourne que si tu le tapes.

## Limites connues

- L'écran invisible utilise des fonctions de macOS qu'Apple ne documente pas. Une mise à jour du système peut le casser, et l'App Store le refuserait.
- Une fenêtre peut encore apparaître un instant sur ton écran : quelques centièmes de seconde de temps en temps, environ 0,15 s la première fois qu'un dossier s'ouvre dans le miroir, et jusqu'à 0,2 s quand une application comme Numbers crée un document.
- Keynote peut garder un nouveau document dans ton dossier iCloud au lieu de Documents/SSME, et SSME ne te le dit pas encore.
- Avec une clé d'essai NVIDIA, Plans et Météo sont voilés : demande un trajet ou une météo sans nommer l'application, et SSME cherche sur le web.
- Sur un site de messagerie, avec une clé d'essai NVIDIA, SSME peut écrire à quelqu'un mais pas lire tes conversations. C'est essayé sur une page de test ; l'envoi sur le vrai WhatsApp Web n'est pas encore confirmé.
- Sans l'accord d'enregistrement de l'écran, SSME n'a pas d'yeux dans les applications : il lit le nom des boutons et ne peut pas viser une image.
- Un jeu de mémoire de huit paires est gagné environ une fois sur cinq. Les diapositives à faire selon une consigne précise échouent encore plus souvent qu'elles ne réussissent.
- Windows et Linux n'ont jamais été essayés sur un vrai ordinateur. Les téléphones ne sont pas pris en charge.
- Il est plus lent qu'une personne pour les choses simples, souvent 20 à 60 secondes.

## Participer

Essaie-le sur ton propre travail et raconte ce qui s'est passé : les [formulaires](.github/ISSUE_TEMPLATE) prennent deux minutes, en français ou en anglais. Pour changer le code, lis [CONTRIBUTING.md](CONTRIBUTING.md). Pour un problème de sécurité, lis [SECURITY.md](SECURITY.md).

Licence MIT.
