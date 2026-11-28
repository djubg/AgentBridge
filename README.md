# AgentBridge

AgentBridge est une application Windows qui ajoute des outils MCP locaux à Codex. Elle liste des répertoires autorisés, recherche des fichiers et lit leurs métadonnées. Le tableau de bord affiche les appels observés, leurs erreurs et les mesures d’optimisation disponibles. L’application fonctionne sans compte, sans clé API et sans ajouter de modèle.

## Installer et essayer avec Codex

L’installation standard a été validée sous Windows 11 x64. Pour Windows 10 x64, la compatibilité sera documentée à partir des retours utilisateurs.

1. Ouvrez `dist/0.1.6/AgentBridge-Setup-x64.exe` et laissez cochée l’option **Relier les clients IA installés et utiliser les dossiers déjà approuvés**. Le Setup installe le serveur et inscrit AgentBridge dans les profils locaux détectés. Il crée le raccourci du menu Démarrer et conserve les autres entrées MCP.
2. Ouvrez un chat dans un dossier déjà approuvé par le client. Si le client était ouvert pendant l’installation, il peut relire ses réglages au prochain lancement. Codex peut sélectionner AgentBridge automatiquement pour une demande de recherche de fichiers ou de comparaison de métadonnées.
3. L’écran **Connexions** permet de vérifier le raccordement. L’écran **Sécurité** permet de suspendre un profil, de couper l’accès automatique ou d’autoriser un dossier manuellement lorsque le client ne fournit aucune racine approuvée. Les validations imposées par le client restent applicables. [Approbations Cursor](https://cursor.com/docs/mcp#tool-approval).

Le Setup détecte aussi Claude Desktop et Cursor et prépare leur configuration locale. Il utilise le profil `Claude-Data` lorsque Claude Desktop MSIX l’a déjà créé. Le parcours portable `dist/0.1.6/AgentBridge/AgentBridge.exe` laisse la configuration des clients à l’utilisateur. Une configuration personnalisée en conflit requiert un diagnostic dans **Connexions**.

La fermeture de la fenêtre la place dans la zone de notification Windows. Le menu de l’icône permet de la rouvrir, de mettre les outils en pause ou de quitter l’interface. Le processus MCP appartient au client qui l’a lancé. L’**Arrêt d’urgence** suspend les outils même si un client conserve son processus ouvert. **Déconnecter Codex** retire l’entrée correspondante et suspend le profil. Pour Claude Desktop ou Cursor, fusionnez l’extrait affiché dans **Connexions** avec la configuration existante de l’application. L’interface peut suspendre ces profils. Le retrait de leur entrée MCP se fait dans leur configuration.

Dans **Connexions**, sélectionnez un profil pour lire sa configuration MCP, le nombre de processus actifs, le dernier état des dossiers observé et le nombre d’autorisations manuelles. L’écran distingue un client qui n’annonce pas de dossiers, une réponse vide, des dossiers refusés et une demande qui échoue. **Tester le MCP local** vérifie que le serveur démarre avec une base temporaire sans dossiers autorisés. Pour Cursor, le diagnostic de configuration vérifie `%USERPROFILE%\.cursor\mcp.json`.

Lors d’une mise à niveau, le Setup réutilise le raccordement standard ou migre un paquet portable AgentBridge reconnu qui utilise la même base Codex. La désinstallation retire les entrées ajoutées par le Setup et rétablit le raccordement portable qu’il a migré. Les réglages et l’historique utilisent la même base locale.

Dans **Sécurité**, la case **Autoriser la lecture des métadonnées des dossiers de travail approuvés pour ce profil** permet de suivre les dossiers de session annoncés par un hôte MCP. Si Codex n’annonce pas de dossiers, AgentBridge vérifie le dossier du tour fourni par Codex et son approbation dans le profil identifié par **Connecter Codex**. Si le client omet cette information, l’accès passe par les autorisations manuelles. Si l’interface affiche **À reconnecter**, retirez puis recréez le raccordement depuis AgentBridge.

### Installer l’extension locale dans Claude Desktop

Pour le parcours par extension, dans **Paramètres → Application de bureau → Extensions → Gérer → Paramètres avancés → Installer une extension**, sélectionnez `dist/0.1.6/AgentBridge-Claude.mcpb`. Après installation, l’entrée **AgentBridge** doit afficher **Running** dans **Serveurs MCP locaux**. Le paquet contient le serveur Windows x64 et son runtime. Claude affiche une confirmation pour cette extension locale non vérifiée. [Documentation Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

Le profil **Claude Desktop** utilise la base locale d’AgentBridge. Le mode Chat testé dans Claude Desktop 6.28899.6 ne fournit pas de dossiers de session via `roots/list`. Pour lui donner accès aux métadonnées d’un dossier, autorisez ce dossier pour Claude Desktop depuis **Sécurité**. Pour régénérer l’extension depuis le paquet Windows compilé, exécutez `py -3.12 packaging\build_claude.py`.

## Données, permissions et mesures

- Le transport MCP est `stdio`, au travers des flux du processus enfant. Les chemins transmis aux outils sont relatifs à un dossier autorisé. Les lecteurs réseau, liens, jonctions et noms Windows ambigus sont exclus. Le serveur ne lit aucun contenu de fichier. Les profils sont dérivés de la commande de lancement et partagent le compte Windows courant. Tout processus qui utilise déjà ce compte conserve les permissions que Windows lui accorde.
- Les listes et recherches présentent jusqu’à 100 résultats par page, un total, les exclusions et un curseur de continuation. Elles examinent au maximum 5 000 entrées sur 12 niveaux. Si la limite est atteinte, utilisez un sous-dossier. Le cache en mémoire par processus est valable 12 secondes. `fresh=true` force une nouvelle lecture. Après une modification des résultats, un curseur peut expirer. Reprenez alors à la première page.
- `search_files(view="paths")` renvoie les chemins dans `items`. La vue `metadata`, utilisée par défaut, renvoie aussi leur type, leur taille et leur date de modification.
- Le journal SQLite se trouve dans `%LOCALAPPDATA%\AgentBridge\state.sqlite3`. Il contient les noms d’outils, les états, les durées et les tailles des réponses, sans les arguments ni le contenu des réponses. **Effacer l’historique** supprime les appels et les tâches de la base active. Les copies et sauvegardes de la base relèvent du système qui les conserve.
- `task_open` et `task_close` regroupent les appels qui portent le `task_id` obtenu à l’ouverture. La réussite et le nombre de reprises éventuelles sont déclarés par le client. Une tâche sans clôture reste ouverte et est exclue du calcul du taux de réussite.
- **Optimisation** détecte les paires d’outils répétées dans au moins deux tâches déclarées réussies. Le regroupement `batch_metadata` se lance sur demande et rapporte les erreurs par chemin. Le bouton **Lancer le banc local** compare le jeu de données fictif avec et sans cache, JSON compact et regroupement.
- Les octets économisés dans le tableau de bord représentent la différence de mise en forme du même résultat JSON. Les tokens, les quotas d’abonnement, les coûts et le temps économisé sur une session réelle sont indisponibles via les outils du MVP.

### Exporter les mesures

Dans **Tableau de bord**, **Exporter les tâches (CSV)…** produit une ligne par tâche, avec le profil, l’état, la durée et les compteurs. Une tâche ouverte apparaît avec une fin vide. Le fichier distingue les reprises déclarées par le client des reprises unitaires du workflow. Il contient les mesures des appels associés à une tâche, sans chemins, arguments ni réponses. Dans **Optimisation**, lancez le banc local, puis utilisez **Exporter le banc (CSV)…** pour enregistrer les deux variantes. Les mesures indisponibles restent vides.

### Suivre les changements d’un dossier

Demandez à votre agent de relever les changements d’un dossier autorisé. `compare_metadata` établit la référence au premier appel. Les appels suivants renvoient les fichiers ajoutés, modifiés et supprimés, puis avancent la référence. `view="full"` relit le dernier relevé complet. Utilisez `next_cursor` avec les mêmes paramètres pour lire la suite avant de lancer une autre comparaison.

Le format v1 conserve les chemins relatifs, tailles, dates de modification et différences dans SQLite. Les relevés persistent entre sessions, avec un maximum de 16 dossiers ou sous-dossiers par profil. **Effacer l’historique** les efface. Retirer un dossier autorisé efface ses relevés. Le comparateur parcourt les fichiers sans lire leur contenu. Un renommage apparaît comme une suppression et un ajout. Un changement de contenu qui conserve la même taille et la même date de modification peut échapper à la comparaison.

Les mesures dans Codex couvrent les appels et la taille des réponses lorsque seul le détail des changements est nécessaire. [Banc reproductible et résultats](RAPPORT.md#relevé-différentiel-et-relevé-complet-dans-codex).

### Réutiliser une lecture groupée

Dans **Optimisation → Workflow · Métadonnées par lot v1**, sélectionnez le profil client puis cliquez sur **Tester et valider**. AgentBridge vérifie les résultats sur deux jeux de fichiers fictifs et conserve la validation pour ce profil. Le client peut alors appeler `run_workflow` avec le `root_id` d’un dossier autorisé et les chemins relatifs. Les éléments en échec sont retentés à l’unité. La réponse indique le nombre d’erreurs initiales, de reprises et d’erreurs restantes. Vous pouvez retirer la validation depuis le même écran.

## Utilisé sur son propre code

AgentBridge a été utilisé via Codex pour inventorier les neuf modules Python de son dépôt en version 0.1.0. Sur cinq essais par variante, la lecture groupée a réduit le nombre d’appels MCP de 12 à 4 par inventaire, avec des métadonnées identiques. La durée médiane du parcours local est passée de 110,97 ms à 41,39 ms sur le PC de test. L’essai porte sur les outils MCP et ne comporte aucun tour de modèle. [Méthode et résultats complets](RAPPORT.md#cas-réel--inventaire-des-sources-dagentbridge-dans-codex).

Pour la livraison 0.1.1, deux sessions Codex avec un tour de GPT-6.2-Sol chacune ont vérifié les quatre fichiers de distribution. La vérification groupée a effectué **1 appel MCP au lieu de 4**, avec les mêmes tailles de fichiers. Sur cette paire d’essais, le total de tokens était proche dans les deux sessions. [Mesures du contrôle de livraison](RAPPORT.md#cas-réel-avec-modèle--contrôle-de-la-livraison-011).

## Développer et vérifier

Dans PowerShell, à la racine du projet, avec Python 3.12 et `uv` installés.

```powershell
uv sync --locked --python 3.12
uv run --locked python -m agentbridge
uv run --locked python -m agentbridge benchmark
uv run --locked python -m unittest discover -s tests -v
```

Ajoutez temporairement `AGENTBRIDGE_TEST_CODEX=1` pour le test du client Codex installé. Le test configure un profil temporaire et appelle un outil par l’API locale App Server sans solliciter de modèle.

```powershell
$env:AGENTBRIDGE_TEST_CODEX='1'
uv run --locked python -m unittest discover -s tests -v
Remove-Item Env:AGENTBRIDGE_TEST_CODEX
```

L’interface fournit les chemins absolus à copier dans votre configuration MCP. La commande serveur équivalente est `python -m agentbridge --db <chemin-SQLite-absolu> mcp --client codex`. Utilisez le Python de l’environnement installé par `uv`. Pour isoler les permissions et l’historique, passez le même `--db` à l’interface et au serveur.

Reconstruction sur Windows x64. Le premier script construit l’application portable. La variante `-Installer` utilise le compilateur Inno Setup `ISCC.exe`.

```powershell
.\build.ps1
.\build.ps1 -Installer -IsccPath 'C:\chemin\vers\ISCC.exe'
py -3.12 packaging\smoke_test.py
```

Pour construire dans un dossier versionné pendant qu’un autre paquet est ouvert, donnez la même destination à PyInstaller et à Inno Setup.

```powershell
$releasePath = Join-Path $PWD.ProviderPath 'dist\0.1.6'
uv run --locked --group build python -m PyInstaller --noconfirm --workpath build\0.1.6 --distpath $releasePath packaging\AgentBridge.spec
$innoCompiler = 'C:\chemin\vers\ISCC.exe'
& $innoCompiler '-q' "-dBuildOutput=$releasePath" 'packaging\AgentBridge.iss'
py -3.12 packaging\smoke_test.py --setup dist\0.1.6\AgentBridge-Setup-x64.exe
```

| Fichier | Responsabilité |
| --- | --- |
| `agentbridge/server.py`, `connection.py` | Serveur MCP officiel et intégrations clientes |
| `agentbridge/engine.py`, `files.py` | Exécution, permissions de parcours, cache et filtrage |
| `agentbridge/store.py` | Permissions persistantes, journal, tâches et séquences répétées |
| `agentbridge/ui.py` | Interface et zone de notification |
| `agentbridge/benchmark.py` | Comparaison locale, sans modèle ni fichiers personnels |

Consultez le [rapport de validation](RAPPORT.md) pour les résultats et la couverture. Références des intégrations [Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli), [transport MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [SDK Python MCP](https://py.sdk.modelcontextprotocol.io/v1/), [Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop), [Cursor](https://cursor.com/docs/mcp).
