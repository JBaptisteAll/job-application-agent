# Guide d'utilisation

[English](guide.md) | **Français**

De l'installation à votre première candidature, sans connaissance en programmation. Il suffit de savoir copier une commande dans un terminal.

L'outil lit votre export LinkedIn et crée votre profil, que vous corrigez. Ensuite, pour chaque offre d'emploi, il vous montre ce qui correspond et ce qui manque, puis il écrit un CV et une lettre si vous décidez de postuler. **Il n'envoie jamais rien à votre place.**

| Étape | Quand | Commande |
| --- | --- | --- |
| [1. Vérifier ce qu'il vous faut](#1-vérifier-ce-quil-vous-faut) | Une seule fois | |
| [2. Installer l'outil](#2-installer-loutil) | Une seule fois | |
| [3. Récupérer votre export LinkedIn](#3-récupérer-votre-export-linkedin) | Une seule fois, jusqu'à 24 heures d'attente | |
| [4. Créer votre profil](#4-créer-votre-profil) | Une seule fois | `/init-profil` |
| [5. Relire votre profil](#5-relire-votre-profil) | Une fois, puis quand vous voulez | |
| [6. Préparer une candidature](#6-préparer-une-candidature) | Pour chaque offre | `/candidature` |
| [7. Mettre votre profil à jour](#7-mettre-votre-profil-à-jour) | Quand votre LinkedIn a changé | `/update-profil` |

Envie de voir le résultat avant de donner vos données ? Faites l'étape 2, puis [essayez avec une personne inventée](#essayer-avec-une-personne-inventée).

## 1. Vérifier ce qu'il vous faut

| Il vous faut | Pourquoi | Prix |
| --- | --- | --- |
| Un ordinateur sous Windows 10 ou 11, macOS 13 ou plus récent, ou Linux | L'outil fonctionne sur votre ordinateur | |
| Un abonnement Claude payant, ou un compte Claude Console | L'outil fonctionne dans Claude Code, qui n'est pas compris dans l'offre gratuite de Claude | [Voir les prix](https://claude.com/pricing) |
| Un compte LinkedIn | Votre profil vient de votre export LinkedIn | Gratuit |
| Git, uv et Claude Code, installés à l'étape 2 | Télécharger l'outil, le faire fonctionner, parler avec Claude | Gratuits |
| LibreOffice (conseillé) | Créer les PDF et garder votre CV sur une page | Gratuit |

L'outil est gratuit, mais chaque commande utilise une partie des limites de votre abonnement Claude, ou du crédit de votre compte Console. `/init-profil` est la plus longue, et ne sert qu'une fois.

> **Vos données.** Vos fichiers restent sur votre ordinateur et ne vont jamais sur GitHub. En revanche, ce que Claude lit pour vous aider est envoyé à Anthropic, l'entreprise qui crée Claude. Lisez [ce qui est envoyé, et ce qui ne l'est pas](../README.fr.md#ce-qui-est-envoyé-à-anthropic) avant de commencer.

## 2. Installer l'outil

### Installer les programmes

**Sous Windows**, ouvrez PowerShell : touche Windows, tapez `PowerShell`, puis Entrée. Ouvrez-le normalement, pas en administrateur : la ligne doit commencer par `PS C:\Users\`, suivi de votre nom. Copiez ces commandes une par une :

```powershell
winget install --id Git.Git -e --source winget
winget install --id astral-sh.uv -e
winget install --id TheDocumentFoundation.LibreOffice -e
irm https://claude.ai/install.ps1 | iex
```

Si `winget` vous demande d'accepter des conditions, tapez `Y`, puis Entrée. La dernière commande installe Claude Code. Elle n'affiche rien pendant le téléchargement : attendez la fin.

<details>
<summary><strong>Sous macOS ou Linux</strong></summary>

Le parcours complet a été essayé sous Windows. Il n'a pas encore été essayé sous macOS et Linux.

1. Installez Git : `xcode-select --install` sous macOS, `sudo apt install git` sous Ubuntu et Debian.
2. Installez uv, puis Claude Code :

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   curl -fsSL https://claude.ai/install.sh | bash
   ```

3. Installez [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/).

</details>

**Fermez le terminal, puis ouvrez-en un nouveau** : il ne connaît les nouveaux programmes qu'après cela. Vérifiez ensuite l'installation :

```text
git --version
uv --version
claude --version
```

Chaque commande doit afficher un numéro de version. Sinon, voir les [problèmes courants](#problèmes-courants).

### Télécharger l'outil

```text
cd ~
git clone https://github.com/JBaptisteAll/job-application-agent.git
cd job-application-agent
uv sync
```

L'outil est maintenant dans le dossier `job-application-agent` de votre dossier personnel. `uv sync` installe le reste, Python compris. Vérifiez que tout fonctionne :

```text
uv run check-ready
```

La réponse doit commencer par « Il manque des fichiers de profil » : c'est normal, vous allez les créer.

### Ouvrir Claude Code

Toujours dans le dossier `job-application-agent` :

```text
claude
```

La première fois, Claude Code vous demande de vous connecter à votre compte Claude, puis si vous faites confiance à ce dossier. Répondez oui.

Pour les fois suivantes, deux commandes suffisent :

```text
cd ~/job-application-agent
claude
```

Pour quitter Claude Code, tapez `/exit`.

> **Où taper les commandes ?** Celles qui commencent par `/` se tapent dans Claude Code. Toutes les autres se tapent dans le terminal : ouvrez une deuxième fenêtre, puis tapez d'abord `cd ~/job-application-agent`.

## 3. Récupérer votre export LinkedIn

**Avant de le demander, complétez votre profil LinkedIn.** L'outil n'invente rien : une expérience sans description reste vide. Décrivez ce que vous avez fait, avec quels outils et pour quel résultat.

1. Sur LinkedIn, cliquez sur **Vous**, puis **Préférences et confidentialité**, **Confidentialité des données** et **Télécharger vos données**.
2. Cochez le premier rond, qui commence par **« Téléchargez des archives de données plus importantes »**. L'autre choix ne donne qu'une partie de vos données.
3. Demandez l'archive. LinkedIn vous envoie un email dans les 24 heures.
4. Téléchargez le fichier `.zip` avec le lien reçu, qui fonctionne pendant 72 heures. **Ne l'ouvrez pas et ne le décompressez pas.**
5. Déposez-le dans le dossier `user_data/linkedin_export/` de l'outil. Pour ouvrir ce dossier depuis PowerShell :

   ```powershell
   explorer user_data\linkedin_export
   ```

LinkedIn change parfois le nom de ses menus. Si vous ne les trouvez pas, cherchez « Télécharger vos données » dans les réglages.

**Vous avez d'anciennes lettres de motivation ?** Déposez-en jusqu'à 5, en PDF ou en Word, dans `user_data/cover_letters/`. L'outil s'en sert pour écrire dans votre style. C'est facultatif.

## 4. Créer votre profil

Ouvrez Claude Code dans le dossier de l'outil, puis tapez :

```text
/init-profil
```

### Répondre aux questions

L'outil demande d'abord votre langue, puis pose 12 questions courtes, une par message. Répondez `passer` pour sauter une question : vous pourrez la compléter plus tard.

| Question | Ce que vous répondez | Exemple |
| --- | --- | --- |
| 1. Postes visés | 1 à 3 postes, le plus important d'abord | `Data Analyst, Analytics Engineer` |
| 2. Contrat | `CDI`, `CDD`, `freelance`, `alternance` ou `stage` | `CDI` |
| 3. Zone de recherche | La zone, puis la ville à afficher sur le CV. L'outil demande ensuite s'il y en a une autre | `Lyon et alentours → Lyon`, puis `non` |
| 4. Télétravail | `sur site`, `hybride`, `full remote` ou `indifférent` | `hybride` |
| 5. Disponibilité | `immédiate` ou `préavis` | `immédiate` |
| 6. Ambition à long terme | Un texte libre, ou `aucun` | `Analytics Engineer` |
| 7. Postes ou entreprises à éviter | Un texte libre, ou `aucun` | `aucun` |
| 8. Adresse LinkedIn | `oui` si celle proposée est la bonne | `oui` |
| 9. Adresse GitHub | L'adresse, `passer`, ou `ne pas afficher` | `ne pas afficher` |
| 10. Domaine d'études | Une réponse par formation | `Statistiques` |
| 11. Style d'écriture | `posts` (vos posts LinkedIn), `lettres`, `les deux` ou `aucun` | `posts` |
| 12. Centres d'intérêt, concours, open source | Une liste, ou `aucun`. L'outil vous fait confirmer le type | `Course à pied`, puis `oui` |

### Vérifier le tableau

L'outil affiche un tableau de vos réponses. Tout est juste ? Répondez `ok`. Sinon, dites ce qu'il faut changer.

Il écrit ensuite les textes de votre profil, en français et en anglais. Cela prend quelques minutes. À la fin, il vous dit ce qu'il faut relire et vous pose parfois des questions sur un chiffre utile, par exemple un nombre d'utilisateurs. Si vous ne connaissez pas le chiffre, ne changez rien.

## 5. Relire votre profil

C'est l'étape la plus importante : **tous vos CV et toutes vos lettres viennent de ces trois fichiers.** Une erreur ici se retrouvera partout.

| Fichier dans `user_data/` | Contenu |
| --- | --- |
| `profil.md` | Vos coordonnées, votre recherche, vos formations, vos compétences, votre style |
| `experiences.md` | Vos expériences, avec une réserve de phrases pour les CV |
| `projets.md` | Vos projets |

Ouvrez-les avec le Bloc-notes, VS Code ou un autre éditeur de texte, mais pas avec Word :

```powershell
notepad user_data\profil.md
```

### Ce que vous devez faire

- **Vérifiez chaque phrase, en français et en anglais.** Les textes marqués `src: ai` ont été écrits par l'IA. Gardez seulement ce que vous sauriez expliquer en entretien.
- **Complétez les `[INCOMPLETE]`.** Une valeur vide n'apparaît sur aucun document.
- **Remplacez chaque `[XX ?]` par le vrai chiffre**, ou réécrivez la phrase sans chiffre. Tant qu'il en reste un, la phrase n'est sur aucun CV.
- **Quand un fichier est relu**, remplacez `reviewed: false` par `reviewed: true`, tout en haut.

### Ce que vous pouvez faire

| Vous voulez | Faites ceci |
| --- | --- |
| Cacher votre téléphone, votre email ou un lien | Remplacez la valeur par `[INVISIBLE]` |
| Cacher une expérience ou un projet | Remplacez `Visible : oui` par `Visible : non` |
| Interdire un détail dans tous vos documents | Ajoutez `- Exclusions : le détail` sous la ligne `Visible` |

Ne supprimez pas les commentaires `<!-- src: ... -->` et ne changez pas les identifiants comme `b1` : l'outil en a besoin.

Pour savoir ce qu'il reste à compléter, tapez dans PowerShell :

```text
uv run check-ready
```

## 6. Préparer une candidature

Dans Claude Code, tapez `/clear` pour partir d'une conversation vide, puis :

```text
/candidature
```

### Donner l'offre

L'outil demande le lien de l'offre, puis son texte. **Le plus sûr est de coller le texte** : sur la page de l'offre, Ctrl+A puis Ctrl+C. Les menus et les autres offres de la page ne gênent pas, l'outil les retire.

Avec le lien seul, l'outil essaie de lire la page. Claude Code vous montre d'abord le lien : acceptez seulement si c'est exactement celui de l'offre. LinkedIn, Indeed et Welcome to the Jungle refusent cette lecture, il faut donc coller le texte.

### Lire l'analyse

L'outil affiche une note sur 100, vos points forts, ce qui manque et les alertes, comme un lieu hors de votre zone.

- **La note compare votre profil avec l'offre.** Ce n'est pas votre chance d'être pris.
- **Comparez l'analyse avec l'offre.** Si l'IA a mal lu un point, dites-le : l'outil corrige et recalcule.
- **Il manque une compétence que vous avez vraiment ?** Ajoutez-la dans la section 6 de `profil.md`, puis dites-le à l'outil.

### Décider

L'outil demande si vous voulez postuler ou écarter l'offre. **Il ne décide jamais pour vous.** Si vous écartez l'offre, il s'arrête là et garde l'analyse.

Si vous postulez, il écrit le CV et la lettre dans la langue de l'offre, vérifie les chiffres et les compétences, fait une deuxième relecture, puis crée les fichiers.

### Récupérer vos documents

Ils sont dans `user_data/applications/`, dans un dossier au nom de l'entreprise et à la date du jour :

| Fichier | À quoi il sert |
| --- | --- |
| `CV_Prénom_Nom_Poste.docx` et `.pdf` | Votre CV |
| `LM_Prénom_Nom_Poste.docx` et `.pdf` | Votre lettre, nommée `Cover_Letter_...` pour une offre en anglais |
| `analyse.md` | L'analyse complète, à relire avant un entretien, avec une place pour vos notes |
| `offer.txt` | Le texte de l'offre, utile si l'annonce disparaît |

Les autres fichiers du dossier servent à l'outil.

**Relisez le CV et la lettre en entier avant de les envoyer.** L'outil fait des vérifications, mais il ne voit pas tout : vous restez responsable de ce que vous envoyez.

### Changer quelque chose

| Vous voulez | Faites ceci |
| --- | --- |
| Changer une phrase ou un choix | Demandez-le dans la conversation. L'outil crée une nouvelle version et garde l'ancienne |
| Corriger une information fausse | Corrigez-la dans votre profil, puis dites-le à l'outil. Les prochains CV seront justes aussi |
| Faire une petite retouche | Changez le fichier Word, puis recréez le PDF (commande ci-dessous) |
| Reprendre une candidature plus tard | `/candidature` suivi du nom du dossier, par exemple `/candidature exemple-sante_2026-12-31` |
| Changer les règles d'écriture des lettres | Modifiez `user_data/regles_lettre.md`, créé avant votre première lettre |

```text
uv run export-pdf "user_data/applications/exemple-sante_2026-12-31"
```

## 7. Mettre votre profil à jour

**Pour un petit changement**, modifiez directement vos fichiers de profil.

**Quand votre LinkedIn a beaucoup changé**, demandez un nouvel export (étape 3), déposez-le dans le même dossier, puis tapez dans Claude Code :

```text
/update-profil
```

L'outil ajoute les nouvelles expériences, projets, compétences et certifications. **Il ne change jamais ce que vous avez déjà écrit** : les autres différences sont dans `user_data/work/update_report.md`, et vous décidez. Relisez ensuite les textes ajoutés.

**Pour changer la langue de l'outil**, relancez `/init-profil`. Il demande seulement la langue, et ne traduit pas ce que vous avez écrit. La langue des CV et des lettres reste celle de chaque offre.

**Pour installer la dernière version de l'outil**, quittez Claude Code, puis tapez dans le dossier de l'outil :

```text
git pull
uv sync
```

Vos fichiers personnels ne sont pas touchés.

## Essayer avec une personne inventée

Camille Exemple n'existe pas. Son export LinkedIn est fourni avec l'outil, pour essayer tout le parcours sans aucune vraie donnée. L'essai utilise votre abonnement Claude, comme une vraie candidature.

1. Créez une deuxième copie de l'outil, pour ne jamais mélanger Camille avec vos données :

   ```text
   cd ~
   git clone https://github.com/JBaptisteAll/job-application-agent.git essai-camille
   cd essai-camille
   uv sync
   uv run fictional-archive
   claude
   ```

2. Tapez `/init-profil`, choisissez `français`, puis donnez les réponses de la colonne « Exemple » du [tableau des questions](#répondre-aux-questions). Répondez `ok` au tableau de vos réponses.
3. Tapez `/clear`, puis `/candidature`. Répondez `passer` pour le lien, puis collez le texte du fichier [`evaluation/offers/data-analyst/offer.txt`](../evaluation/offers/data-analyst/offer.txt).
4. Répondez `je postule`. Le CV et la lettre de Camille sont dans `user_data/applications/`.

Les liens de Camille ne mènent à aucun profil, c'est normal.

Pour supprimer l'essai, quittez Claude Code et fermez les fichiers ouverts, puis tapez dans PowerShell :

```powershell
cd ~
Remove-Item essai-camille -Recurse -Force
```

## Supprimer vos données

Dans le dossier de l'outil, cette commande supprime votre export, votre profil et toutes vos candidatures. **Elle ne peut pas être annulée** : copiez d'abord ailleurs les CV et les lettres que vous voulez garder.

```text
git clean -fdX user_data/
```

Claude Code garde aussi vos conversations sur votre ordinateur, dans le dossier `.claude/projects` de votre dossier personnel. Cette commande ne les supprime pas.

## Problèmes courants

### Installation

| Ce que vous voyez | Ce qu'il faut faire |
| --- | --- |
| `git`, `uv` ou `claude` n'est pas reconnu | Fermez toutes les fenêtres du terminal, puis ouvrez-en une nouvelle |
| `claude` n'est toujours pas reconnu | Suivez la [solution de la documentation de Claude Code](https://code.claude.com/docs/en/terminal-guide#windows-troubleshooting) (en anglais) |
| `winget` n'est pas reconnu | Installez [Git](https://git-scm.com/downloads/win), [uv](https://docs.astral.sh/uv/getting-started/installation/) et [LibreOffice](https://www.libreoffice.org/download/download-libreoffice/) depuis leur site |
| `irm` n'est pas reconnu | Vous êtes dans l'invite de commandes. Ouvrez PowerShell à la place |
| `/init-profil` n'existe pas dans Claude Code | Claude Code n'est pas ouvert dans le bon dossier. Quittez-le, tapez `cd ~/job-application-agent`, puis `claude` |

### Profil

| Ce que vous voyez | Ce qu'il faut faire |
| --- | --- |
| « Aucune archive trouvée » | Déposez le `.zip` dans `user_data/linkedin_export/`, puis répondez `ok` |
| « Ce .zip ne ressemble pas à un export LinkedIn » | Téléchargez de nouveau l'archive depuis l'email de LinkedIn, sans la décompresser |
| Une expérience est vide | Elle n'a pas de description sur LinkedIn. Complétez-la dans `experiences.md` |

### Candidature

| Ce que vous voyez | Ce qu'il faut faire |
| --- | --- |
| La page de l'offre n'est pas lue | Collez le texte de l'offre (Ctrl+A, puis Ctrl+C sur la page) |
| Il n'y a pas de PDF | Installez LibreOffice, puis lancez `uv run export-pdf` avec le dossier de la candidature |
| « Impossible d'écrire », suivi du nom d'un PDF | Le PDF est ouvert. Fermez-le, puis recommencez |
| Le CV dépasse une page | Cachez une expérience peu utile avec `Visible : non`, ou raccourcissez le CV dans Word |
| Une phrase n'est jamais sur vos CV | Cherchez un `[XX ?]` dans cette phrase, ou un `Visible : non` au-dessus |
| Claude Code annonce que votre limite est atteinte | Attendez l'heure indiquée, puis écrivez `continue`. Si la conversation est fermée, `/candidature` suivi du nom du dossier reprend une offre déjà analysée |

Votre problème n'est pas dans la liste ? [Ouvrez une issue](https://github.com/JBaptisteAll/job-application-agent/issues) en anglais ou en français. **N'y mettez jamais votre CV, votre export ou vos coordonnées** : tout le monde peut la lire.
