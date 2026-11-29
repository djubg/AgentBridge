# Guide AgentBridge

[Accueil et téléchargement](../README.md)

## Installation et connexions

Le Setup standard détecte Codex, Claude Desktop et Cursor et prépare leurs configurations locales. Il utilise le profil `Claude-Data` lorsque Claude Desktop MSIX l’a créé. Fermez le client ou relancez-le pour qu’il relise les réglages. Le parcours portable laisse la configuration à l’utilisateur. Pour les autorisations de Cursor, consultez sa [documentation MCP](https://cursor.com/docs/mcp#tool-approval).

La fermeture de la fenêtre la place dans la zone de notification Windows. Le menu de l’icône permet de la rouvrir, de mettre les outils en pause ou de quitter l’interface. Le processus MCP appartient au client qui l’a lancé. L’**Arrêt d’urgence** suspend les outils même si un client conserve son processus ouvert. **Déconnecter Codex** retire l’entrée correspondante et suspend le profil. Pour Claude Desktop ou Cursor, fusionnez l’extrait affiché dans **Connexions** avec la configuration existante de l’application. L’interface peut suspendre ces profils. Le retrait de leur entrée MCP se fait dans leur configuration.

Dans **Connexions**, sélectionnez un profil pour lire sa configuration MCP, le nombre de processus actifs, le dernier état des dossiers observé et le nombre d’autorisations manuelles. L’écran distingue un client qui n’annonce pas de dossiers, une réponse vide, des dossiers refusés et une demande qui échoue. **Tester le MCP local** vérifie que le serveur démarre avec une base temporaire sans dossiers autorisés. Pour Cursor, le diagnostic de configuration vérifie `%USERPROFILE%\.cursor\mcp.json`.

Lors d’une mise à niveau, le Setup réutilise le raccordement standard ou migre un paquet portable AgentBridge reconnu qui utilise la même base Codex. La désinstallation retire les entrées ajoutées par le Setup et rétablit le raccordement portable qu’il a migré. Les réglages et l’historique utilisent la même base locale.

Dans **Sécurité**, la case **Autoriser la lecture des métadonnées des dossiers de travail approuvés pour ce profil** permet de suivre les dossiers de session annoncés par un hôte MCP. Si Codex n’annonce pas de dossiers, AgentBridge vérifie le dossier du tour fourni par Codex et son approbation dans le profil identifié par **Connecter Codex**. Si le client omet cette information, l’accès passe par les autorisations manuelles. Si l’interface affiche **À reconnecter**, retirez puis recréez le raccordement depuis AgentBridge.

### Installer l’extension locale dans Claude Desktop

Pour le parcours par extension, dans **Paramètres → Application de bureau → Extensions → Gérer → Paramètres avancés → Installer une extension**, sélectionnez [AgentBridge-Claude.mcpb](https://github.com/djubg/AgentBridge/releases/latest/download/AgentBridge-Claude.mcpb). Après installation, l’entrée **AgentBridge** doit afficher **Running** dans **Serveurs MCP locaux**. Le paquet contient le serveur Windows x64 et son runtime. Claude affiche une confirmation pour cette extension locale non vérifiée. [Documentation Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

Le profil **Claude Desktop** utilise la base locale d’AgentBridge. Le mode Chat testé dans Claude Desktop 6.28899.6 ne fournit pas de dossiers de session via `roots/list`. Pour lui donner accès aux métadonnées d’un dossier, autorisez ce dossier pour Claude Desktop depuis **Sécurité**. Pour régénérer l’extension depuis le paquet Windows compilé, exécutez `py -3.12 packaging\build_claude.py`.

| Client | Raccordement par le Setup | Accès au dossier et couverture |
| --- | --- | --- |
| Codex | Vérifié dans un profil Windows isolé | Reprise vérifiée dans deux chats du même dossier déjà approuvé, sans autorisation manuelle. Le dossier non approuvé reste inaccessible. |
| Claude Desktop | Écriture du profil MSIX vérifiée et démarrage natif du MCP confirmé en mode Chat | Autorisation AgentBridge par dossier. La reprise a été vérifiée sur le profil Claude avec le SDK MCP. |
| Cursor CLI | Écriture de la configuration vérifiée | Découverte des outils après approbation validée en 0.1.2. Reprise vérifiée au SDK avec autorisation manuelle sur le profil Cursor. |
| Autre hôte MCP stdio | Raccordement à partir de la configuration du client | L’accès automatique requiert les dossiers de session annoncés par l’hôte. Les résultats dépendent du client. |

## Données, permissions et mesures

- Le transport MCP est `stdio`, au travers des flux du processus enfant. Les chemins transmis aux outils sont relatifs à un dossier autorisé. Les lecteurs réseau, liens, jonctions et noms Windows ambigus sont exclus. Le serveur ne lit aucun contenu de fichier. Les profils sont dérivés de la commande de lancement et partagent le compte Windows courant. Tout processus qui utilise déjà ce compte conserve les permissions que Windows lui accorde.
- Les listes et recherches présentent jusqu’à 100 résultats par page, un total, les exclusions et un curseur de continuation. Elles examinent au maximum 5 000 entrées sur 12 niveaux. Si la limite est atteinte, utilisez un sous-dossier. Le cache en mémoire par processus est valable 12 secondes. `fresh=true` force une nouvelle lecture. Après une modification des résultats, un curseur peut expirer. Reprenez alors à la première page.
- `search_files(view="paths")` renvoie les chemins dans `items`. La vue `metadata`, utilisée par défaut, renvoie aussi leur type, leur taille et leur date de modification.
- Le journal SQLite se trouve dans `%LOCALAPPDATA%\AgentBridge\state.sqlite3`. Il contient les noms d’outils, les états, les durées et les tailles des réponses, sans les arguments ni le contenu des réponses. **Effacer l’historique** supprime les appels et les tâches de la base active. Les copies et sauvegardes de la base relèvent du système qui les conserve.
- `task_open` et `task_close` regroupent les appels qui portent le `task_id` obtenu à l’ouverture. La réussite et le nombre de reprises éventuelles sont déclarés par le client. Une tâche sans clôture reste ouverte et est exclue du calcul du taux de réussite.
- **Optimisation** détecte les paires d’outils répétées dans au moins deux tâches déclarées réussies. Le regroupement `batch_metadata` se lance sur demande et rapporte les erreurs par chemin. Le bouton **Lancer le banc local** compare le jeu de données fictif avec et sans cache, JSON compact et regroupement.
- Les octets économisés dans le tableau de bord représentent la différence de mise en forme du même résultat JSON. Les compteurs de tokens utilisés dans le banc Codex proviennent de Codex CLI. [Scénarios et résultats](../RAPPORT.md).

### Exporter les mesures

Dans **Tableau de bord**, **Exporter les tâches (CSV)…** produit une ligne par tâche, avec le profil, l’état, la durée et les compteurs. Une tâche ouverte apparaît avec une fin vide. Le fichier distingue les reprises déclarées par le client des reprises unitaires du workflow. Il contient les mesures des appels associés à une tâche, sans chemins, arguments ni réponses. Dans **Optimisation**, lancez le banc local, puis utilisez **Exporter le banc (CSV)…** pour enregistrer les deux variantes. Les mesures indisponibles restent vides.

### Suivre les changements d’un dossier

Demandez à votre agent de relever les changements d’un dossier autorisé. `compare_metadata` établit la référence au premier appel. Les appels suivants renvoient les fichiers ajoutés, modifiés et supprimés, puis avancent la référence. `view="counts"` actualise le relevé et renvoie seulement les compteurs. Son `changes_cursor` permet de reprendre les détails avec `view="changes"` sans nouveau parcours. `view="full"` relit le dernier relevé complet. Utilisez `next_cursor` avec les mêmes paramètres pour lire la suite avant de lancer une autre comparaison.

Le format v1 conserve les chemins relatifs, tailles, dates de modification et différences dans SQLite. La liste d’export affiche un libellé local du dossier pour les nouveaux relevés. Les relevés persistent entre sessions, avec un maximum de 16 dossiers ou sous-dossiers par profil. **Effacer l’historique** les efface. Retirer un dossier autorisé efface ses relevés. Le comparateur parcourt les fichiers sans lire leur contenu. Un renommage apparaît comme une suppression et un ajout. Un changement de contenu qui conserve la même taille et la même date de modification peut échapper à la comparaison.

Dans **Tableau de bord → Exporter un relevé (CSV)…**, choisissez le relevé puis **Différences** ou **Relevé complet**. Les différences contiennent les chemins relatifs et les catégories `added`, `modified` et `removed`. Le relevé complet contient les chemins relatifs, tailles et dates UTC. Les noms que certains tableurs pourraient traiter comme des formules commencent par une apostrophe dans le CSV.

Les mesures dans Codex couvrent les appels et la taille des réponses lorsque seul le détail des changements est nécessaire. [Banc reproductible et résultats](../RAPPORT.md#relevé-différentiel-et-relevé-complet-dans-codex).

### Réutiliser une lecture groupée

Dans **Optimisation → Workflow · Métadonnées par lot v1**, sélectionnez le profil client puis cliquez sur **Tester et valider**. AgentBridge vérifie les résultats sur deux jeux de fichiers fictifs et conserve la validation pour ce profil. Le client peut alors appeler `run_workflow` avec le `root_id` d’un dossier autorisé et les chemins relatifs. Les éléments en échec sont retentés à l’unité. La réponse indique le nombre d’erreurs initiales, de reprises et d’erreurs restantes. Vous pouvez retirer la validation depuis le même écran.

## Développer et vérifier

Pour suivre une intervention, ouvrez Codex dans le dépôt approuvé et demandez à AgentBridge de créer un relevé du sous-dossier concerné, par exemple `agentbridge/` ou `docs/`. À la reprise, demandez les différences si vous voulez les chemins ou les compteurs si seuls les nombres sont utiles. La comparaison actualise la référence. Utilisez les diffs Git et les tests pour vérifier le contenu du changement.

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
$releasePath = Join-Path $PWD.ProviderPath 'dist\1.0.0'
uv run --locked --group build python -m PyInstaller --noconfirm --workpath build\1.0.0 --distpath $releasePath packaging\AgentBridge.spec
$innoCompiler = 'C:\chemin\vers\ISCC.exe'
& $innoCompiler '-q' "-dBuildOutput=$releasePath" 'packaging\AgentBridge.iss'
py -3.12 packaging\smoke_test.py --setup dist\1.0.0\AgentBridge-Setup-x64.exe
```

| Fichier | Responsabilité |
| --- | --- |
| `agentbridge/server.py`, `connection.py` | Serveur MCP officiel et intégrations clientes |
| `agentbridge/engine.py`, `files.py` | Exécution, permissions de parcours, cache et filtrage |
| `agentbridge/store.py` | Permissions persistantes, journal, tâches et séquences répétées |
| `agentbridge/ui.py` | Interface et zone de notification |
| `agentbridge/benchmark.py` | Comparaison locale, sans modèle ni fichiers personnels |

Consultez le [rapport de validation](../RAPPORT.md) pour les résultats et la couverture. Références des intégrations [Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=cli), [transport MCP](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports), [SDK Python MCP](https://py.sdk.modelcontextprotocol.io/v1/), [Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop), [Cursor](https://cursor.com/docs/mcp).
