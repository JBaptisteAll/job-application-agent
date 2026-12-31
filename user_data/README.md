# user_data

**FR** · Ce dossier contient **toutes tes données personnelles** : ton export LinkedIn, ton profil, tes candidatures. Rien de ce que tu y mets n'est envoyé sur GitHub : seuls les fichiers `README.md` font partie du dépôt. En revanche, ce que Claude lit pour t'aider est envoyé à Anthropic, sans ton téléphone ni ton email : voir [Ce qui est envoyé à Anthropic](../README.fr.md#ce-qui-est-envoyé-à-anthropic).

| Dossier ou fichier | Contenu | Qui le remplit |
| --- | --- | --- |
| `linkedin_export/` | Ton export LinkedIn (`.zip`) | Toi |
| `cover_letters/` | Jusqu'à 5 anciennes lettres de motivation (optionnel) | Toi |
| `profil.md`, `experiences.md`, `projets.md` | Ton profil, à relire et corriger | `/init-profil`, puis toi |
| `regles_lettre.md` | Tes règles d'écriture pour les lettres de motivation, à modifier comme tu veux | L'agent le crée avant ta première lettre, puis toi |
| `archive_snapshot.json` | Copie des données de l'archive utilisées pour ton profil : `/update-profil` s'en sert pour trouver ce qui a changé. Ne le supprime pas. | L'agent |
| `work/` | Fichiers de travail des commandes | L'agent |
| `backups/` | Une copie de tes fichiers de profil, faite avant chaque changement de langue | `/init-profil` |
| `applications/` | Un dossier par candidature : CV, lettre, analyse de l'offre | L'agent |
| `evaluation/` | De vraies offres pour vérifier que l'IA les lit bien (optionnel) : tes bonnes réponses et les résultats | Toi, puis l'agent |

Pour **tout supprimer** en gardant les `README.md`, depuis la racine du dépôt (irréversible) :

```bash
git clean -fdX user_data/
```

---

**EN** · This folder holds **all your personal data**: your LinkedIn export, your profile, your applications. Nothing you put here is sent to GitHub: only the `README.md` files belong to the repository. However, what Claude reads to help you is sent to Anthropic, without your phone and your email: see [What is sent to Anthropic](../README.md#what-is-sent-to-anthropic).

| Folder or file | Content | Filled by |
| --- | --- | --- |
| `linkedin_export/` | Your LinkedIn export (`.zip`) | You |
| `cover_letters/` | Up to 5 former cover letters (optional) | You |
| `profil.md`, `experiences.md`, `projets.md` | Your profile, to review and correct | `/init-profil`, then you |
| `regles_lettre.md` | Your writing rules for cover letters, to edit as you like | Created by the agent before your first letter, then you |
| `archive_snapshot.json` | A copy of the archive data your profile comes from: `/update-profil` uses it to find what changed. Do not delete it. | The agent |
| `work/` | Work files of the commands | The agent |
| `backups/` | A copy of your profile files, made before each change of language | `/init-profil` |
| `applications/` | One folder per application: CV, letter, analysis of the offer | The agent |
| `evaluation/` | Real offers to check that the AI reads them well (optional): your right answers and the results | You, then the agent |

To **delete everything** and keep the `README.md` files, from the repository root (this cannot be undone):

```bash
git clean -fdX user_data/
```
