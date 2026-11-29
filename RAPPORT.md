# Validation d’AgentBridge

## Version 1.0.0 — Reprise de dossier et distribution

### Deux tours successifs dans Codex

Le 29 novembre 2026, quatre conversations éphémères ont effectué deux tours chacune avec Codex App Server 0.172.0 et le binaire AgentBridge 0.1.6. Toutes utilisent GPT-6.2-Sol, effort bas et service standard. Chaque conversation repart d’une référence de 72 fichiers fictifs et conserve 72 fichiers après chaque mutation. Le premier tour demande les compteurs après quatre changements, le second après huit. Les consignes sont identiques, à l’exception de l’argument de vue. Ordre des conversations par paire : `full`, `changes`, puis `changes`, `full`. Pour la vue complète, le relevé est mis à jour au SDK avant le tour.

Les huit réponses finales contiennent les trois compteurs attendus. Le journal JSONL de Codex et SQLite confirment un seul appel réussi par tour. La vue complète utilise 7 312 octets par tour. La vue différentielle utilise 367 octets au premier tour et 551 au second, soit **14 624 → 918 octets** par conversation (−93,7 %). [CSV par tour](mesures/0.1.6-releves-multitour-codex.csv).

| Paire | Tokens totaux au tour 1, complet → différentiel | Tokens totaux au tour 2, complet → différentiel | Somme des tokens des deux tours | Entrée hors cache T1 puis T2 |
| --- | ---: | ---: | ---: | --- |
| 1 | 33 155 → 30 275 | 36 537 → 30 959 | 69 692 → 61 234 (−12,14 %) | 18 088 → 1 796 puis 340 → 673 |
| 2 | 33 147 → 30 289 | 36 505 → 30 991 | 69 652 → 61 280 (−12,02 %) | 18 084 → 15 243 puis 320 → 696 |

Les tokens totaux incluent l’entrée en cache et la sortie de chaque tour. La somme inclut donc le contexte repris au tour suivant. L’entrée hors cache augmente au deuxième tour des deux paires. Les chiffres décrivent quatre conversations d’un scénario contrôlé. La durée d’un chat, le quota consommé et le coût n’ont pas été mesurés.

```powershell
uv run --locked python packaging\benchmark_snapshot_turns.py --pairs 2 --csv mesures\reproduction-multitour-codex.csv
```

### Compteurs seuls, sans tour de modèle

Le binaire Windows 1.0.0 a été testé dans Codex App Server sur deux scénarios de 240 fichiers fictifs, avec cinq essais par scénario. `view="counts"` actualise le relevé puis renvoie les nombres d’ajouts, modifications et suppressions. Le test réutilise `changes_cursor` pour lire les différences de ce même relevé, puis relit la vue complète. Toutes les pages, les chemins et les octets sont vérifiés contre le dossier et SQLite. [CSV des 30 variantes mesurées](mesures/1.0.0-vues-releves-codex.csv).

| Changements | Vue complète | Différences | Compteurs seuls |
| --- | ---: | ---: | ---: |
| 3 | 3 appels, 24 376 octets | 1 appel, 321 octets | 1 appel, 181 octets |
| 120 | 3 appels, 24 385 octets | 2 appels, 5 887 octets | 1 appel, 184 octets |

Les compteurs sont exacts et identiques dans les trois vues. Le nombre d’octets porte uniquement sur le texte MCP. La section suivante mesure la vue compteurs sur un scénario de développement.

```powershell
uv run --locked python packaging\benchmark_snapshots_codex.py --counts --csv mesures\reproduction-vues-codex.csv
```

### Compteurs et différences sur le développement d’AgentBridge

Le 29 novembre 2026, le binaire AgentBridge 1.0.0 a comparé trois états Git de son propre dépôt (`e8401c9`, `4d55e6e`, `16a8d3b`). Chaque état a été reproduit dans un dossier temporaire à partir des chemins, des tailles et des identifiants des objets Git. Les fichiers de test contiennent des octets nuls. Leurs dates sont fixées pour que le comparateur distingue les changements de révision. Le premier tour observe 5 ajouts, 3 modifications et 0 suppression. Le second observe 3 ajouts, 15 modifications et 0 suppression. Les compteurs concordent avec les deux diffs Git.

Deux paires de conversations Codex App Server 0.172.0, deux tours par conversation, GPT-6.2-Sol avec effort bas. Les vues alternent `changes`, `counts`, puis `counts`, `changes`. Le modèle reçoit la même demande de trois compteurs à chaque tour. Les huit résultats sont exacts. Le JSONL et SQLite confirment un seul appel mesuré par tour. [CSV des huit tours](mesures/1.0.0-compteurs-developpement-codex.csv).

| Paire | Texte MCP sur deux tours, différences → compteurs | Tokens totaux sur deux tours | Entrée hors cache sur deux tours |
| --- | ---: | ---: | ---: |
| 1 | 1 759 → 361 octets | 85 076 → 84 474 (−602, −0,71 %) | 22 081 → 21 710 |
| 2 | 1 759 → 361 octets | 84 822 → 84 403 (−419, −0,49 %) | 42 908 → 21 918 |

Le texte MCP baisse de 79,5 %. Une reprise des chemins a été vérifiée au SDK après chacun des quatre tours `counts`, sans nouveau parcours du dossier ni tour de modèle. Avec deux reprises, une conversation totalise 2 120 octets et quatre appels. Demander directement les différences fournit les mêmes chemins en 1 759 octets et deux appels. Les tokens sont les totaux déclarés pour le tour entier. Le cache et l’entrée hors cache ont varié entre les paires. Le banc porte sur ces deux transitions, sans mesure du quota, du coût ou de la durée maximale du chat.

```powershell
uv run --locked python packaging\benchmark_snapshot_turns.py --development --pairs 2 --csv mesures\reproduction-compteurs-codex.csv
```

Pendant le développement de cette mesure, la connexion AgentBridge de Codex a vérifié les métadonnées de sept fichiers ciblés en un appel groupé. Le binaire 1.0.0 a aussi établi une référence dans le vrai dossier `docs/` du dépôt. Après l’édition du guide, le relevé a trouvé une modification (179 octets) puis le curseur a identifié `guide.md` en un appel (222 octets). Ces deux appels de contrôle ont utilisé une autorisation et une base temporaires.

### Reprise par client

| Client | Validation et limite |
| --- | --- |
| Codex App Server 0.172.0 | Deux chats du même dossier approuvé reprennent le relevé sans autorisation AgentBridge ajoutée. Un troisième chat non approuvé reçoit zéro racine. Essai isolé de la 0.1.6 sans modèle, en plus du banc ci-dessus. |
| Claude Desktop 6.28899.6, mode Chat | Démarrage MCP et absence d’annonce de dossiers déjà vérifiés dans l’application. Au SDK, avec le profil Claude et une autorisation manuelle, trois connexions ont produit la référence puis deux reprises exactes sur 72 fichiers fictifs. Par reprise, un appel par vue, 7 816 → 320 octets. Aucun compteur de tokens comparable validé dans ce mode. |
| Cursor | Le client CLI 2026.11.22-e9042b2 a découvert les outils de la 0.1.2 après approbation. La reprise a été exercée au SDK avec le profil Cursor 0.1.6, selon les mêmes paramètres et volumes que Claude. Aucun nouveau tour natif Cursor. |

### Export et paquet Windows

| Vérification | Résultat |
| --- | --- |
| Export CSV | Les deux vues ont produit des CSV distincts depuis le tableau de bord avec une base temporaire. Les tests vérifient aussi les relevés anciens, les chemins relatifs, les noms interprétables comme formules et la conservation du fichier précédent si le relevé est révoqué pendant l’export. |
| Cycle Windows 11 x64, build 26300 | Deux cycles standard isolés. Le premier a mis à niveau la 0.1.6 vers la 1.0.0 avec réglages, autorisation, tâche et relevé conservés. Le second a installé directement la 1.0.0. Le serveur a détecté un ajout, une modification et une suppression et repris leurs détails depuis le curseur. Les deux désinstallations ont retiré les fichiers gérés, raccordements, raccourci et entrée Windows, en conservant la base et les entrées tierces. |
| Distribution | Le Setup x64 en extraction portable expose onze outils et démarre avec zéro autorisation. L’extension Claude contient 1 126 entrées valides et le même serveur par SHA-256. AgentBridge a audité sept fichiers, dont les binaires de 8 096 500 et 8 101 620 octets, le Setup de 22 879 746 octets et le MCPB de 28 973 065 octets. Les 69 tests passent, dont Codex isolé. |
| Signature | Le Setup du dépôt privé est fourni sans signature Authenticode. Les magasins locaux ne fournissent pas de certificat de signature de code approuvé. La version publie les empreintes SHA-256 du Setup et du MCPB pour vérifier l’intégrité des téléchargements. Une signature reconnue requiert une identité d’éditeur vérifiée auprès d’un service de confiance. [Options Microsoft](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options). |

## Version 0.1.6 — Diagnostic des dossiers de session

| Vérification sous Windows 11 x64 | Résultat du 28 novembre 2026 |
| --- | --- |
| Connexions dans AgentBridge | L’écran affiche l’entrée MCP configurée, le nombre de processus actifs, le dernier état des dossiers observé par processus et le nombre d’autorisations manuelles. |
| Claude Desktop 6.28899.6 | Claude Desktop a lancé le serveur temporaire 0.1.6 à l’ouverture d’un chat vide. L’écran Windows compilé affichait **Configurée**, un processus actif et l’absence de la capacité des dossiers de session. Il a affiché zéro processus après la fermeture de Claude. Zéro appel d’outil, zéro autorisation manuelle et aucun tour de modèle. Le fichier Claude d’origine a été restauré octet pour octet. |
| Compatibilité des sessions | 66 tests passent, dont Codex App Server isolé, le cas Claude au SDK et la coexistence avec une ancienne session SQLite. Le diagnostic enregistre un état par processus, sans chemin ni identifiant de chat. |
| Distribution | Onze outils vérifiés sur le Setup en extraction portable et le MCPB extrait. Le binaire MCPB a la même empreinte SHA-256 que le serveur Windows. Une lecture `batch_metadata` dans Codex a confirmé les tailles de l’interface, du serveur, du Setup et du MCPB, respectivement 8 092 993, 8 098 113, 22 878 734 et 28 973 071 octets. |

Le diagnostic reflète la dernière observation de chaque processus connecté à la même base locale. L’autorisation effective reste vérifiée à chaque appel de lecture. L’essai natif porte sur un seul lancement de Claude Desktop et le mode Chat. Le test local de démarrage utilise sa propre base temporaire.

### Installation, mise à niveau et désinstallation

Un cycle complet sous Windows 11 x64 (build 26300), le 28 novembre 2026. Les Setup standard 0.1.5 et 0.1.6 ont tourné silencieusement sous le même compte et dans le même répertoire temporaire, avec les clients de test fermés pendant l’opération. L’installateur a utilisé des profils isolés. Le contrôle a vérifié l’entrée de désinstallation Windows avant le test, entre les deux installations et après le retrait.

| Étape | Résultat vérifié |
| --- | --- |
| Installation 0.1.5 | Binaire 0.1.5, raccourci du menu Démarrer, entrée Windows et raccordements Codex, Claude Desktop et Cursor. Des entrées MCP tierces étaient déjà présentes dans les trois profils de test. |
| Mise à niveau 0.1.6 | Binaire 0.1.6, une seule entrée Windows et une migration SQLite additive. Réglages, autorisation manuelle, tâche clôturée, journal et relevé conservés. Les trois fichiers de configuration MCP sont identiques avant et après la mise à niveau. |
| Reprise après mise à niveau | Le binaire installé relit les trois fichiers du relevé créé en 0.1.5. Le nouveau parcours détecte précisément un ajout, une modification et une suppression. |
| Désinstallation 0.1.6 | Binaires, raccourci et entrée Windows retirés. Un seul retrait des raccordements, retour du TOML de test à ses octets d’origine et conservation des entrées JSON tierces. Base intègre, relevé, historique, réglages et fichier ajouté au répertoire d’installation conservés. |

Les configurations habituelles des trois clients ont été comparées avant et après l’essai. Le cycle couvre le raccordement sur disque. L’exécution dans les clients est couverte par les essais séparés de ce rapport. Le Setup 0.1.6 est fourni sans signature Authenticode.

### Relevé différentiel et relevé complet dans Codex

Mesure effectuée avec Codex App Server 0.172.0 et le serveur Windows AgentBridge 0.1.6. Un seul dossier temporaire autorisé contient 240 fichiers fictifs. Le banc recrée une référence avant chaque essai et conserve 240 fichiers après les changements. Le scénario court effectue un ajout, une modification et une suppression. Le scénario étendu effectue 40 opérations de chaque type. Les noms, tailles et dates sont fixés pour rendre l’essai reproductible.

Chaque scénario comprend cinq essais appariés. `compare_metadata(view="changes")` actualise le relevé et renvoie les changements. `compare_metadata(view="full")` relit ensuite le même relevé actualisé. La limite de 100 éléments par page est identique pour les deux vues. Le banc vérifie le contenu de chaque page, le type de chaque changement et le relevé complet contre l’état du dossier. Le journal SQLite confirme le nombre d’appels et le nombre d’octets de texte MCP. [CSV des essais](mesures/0.1.6-releves-codex.csv).

| Changements sur 240 fichiers | Appels, complet → différentiel | Octets UTF‑8, complet → différentiel | Réduction du texte |
| --- | ---: | ---: | ---: |
| 3 | 3 → 1 | 24 376 → 321 | 98,7 % |
| 120 | 3 → 2 | 24 385 → 5 887 | 75,9 % |

Les cinq paires de chaque scénario donnent les mêmes chiffres. Un second passage indépendant a produit un CSV identique octet pour octet. La création de la référence est hors mesure. La vue complète fournit les métadonnées de tous les fichiers et la vue différentielle fournit les chemins et catégories des changements. La mesure porte sur le texte UTF‑8 des réponses, hors enveloppe de protocole. Le banc n’effectue aucun tour de modèle et ne mesure ni tokens, ni délais. Les résultats dépendent du volume de changements et de la longueur des chemins.

Commande de reproduction depuis les sources et le binaire empaqueté de la 0.1.6.

```powershell
uv run --locked python packaging\benchmark_snapshots_codex.py --csv mesures\reproduction-releves-codex.csv
```

### Tokens des relevés dans Codex

Deux paires de tours isolés dans Codex CLI 0.172.0 avec GPT-6.2-Sol et un effort bas. Le binaire AgentBridge 0.1.6 relit un dossier autorisé de 72 fichiers fictifs, avec un ajout, une modification et une suppression. L’ordre des vues est `full`, `changes`, puis `changes`, `full`. Chaque tour reçoit la même consigne sur les trois compteurs de changements. Seul le paramètre de vue change dans l’appel.

Pour reproduire le scénario, créez une référence par tour dans une base temporaire et désactivez le cache AgentBridge. Utilisez les fichiers `fichier-000.txt` à `fichier-071.txt`, avec une date commune. Supprimez le premier, changez la taille de `fichier-001.txt` et ajoutez `fichier-072.txt`. Pour chaque essai `full`, actualisez le relevé au SDK avant le tour. Pour `changes`, le tour effectue cette actualisation. Limitez Codex à `compare_metadata`, avec une page de 100, et demandez un objet JSON contenant les trois compteurs. Les quatre réponses étaient exactes. Le JSONL et SQLite confirment un seul appel réussi et la taille du texte MCP par tour. Le CSV inclut les tokens d’entrée, leur part en cache et les durées. [Quatre essais](mesures/0.1.6-releves-tokens-codex.csv).

| Paire | Texte MCP `full` → `changes` | Tokens totaux `full` → `changes` | Écart total | Entrée hors cache `full` → `changes` |
| --- | ---: | ---: | ---: | ---: |
| 1 | 7 312 → 320 octets | 45 902 → 45 892 | −10 | 15 559 → 15 554 |
| 2 | 7 312 → 320 octets | 30 295 → 45 912 | +15 617 | 1 745 → 15 604 |

Le texte MCP a baissé de 95,6 % dans les deux paires. Les compteurs de Codex couvrent l’ensemble du tour et varient fortement dans la deuxième paire, y compris l’entrée hors cache. Deux paires ne permettent ni d’isoler cette variation ni d’établir une économie de tokens pour ce scénario. Aucun coût, gain de quota ou allongement d’un chat n’a été mesuré. Claude et les autres clients n’ont pas été mesurés sur ce scénario.

## Version 0.1.5 — Profil Claude Desktop et dossiers de session

| Vérification sous Windows 11 x64 | Résultat du 28 novembre 2026 |
| --- | --- |
| Profil Claude Desktop 6.28899.6 | Le bouton **Edit config** ouvre `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`. Une sonde dans l’ancien profil `Claude-3p` n’a reçu aucune requête. |
| Initialisation native en mode Chat | Une sonde locale temporaire sur le profil actif a reçu `initialize` avec le protocole `2025-11-25`, puis `tools/list`. Le client a omis la capacité `roots`. L’unique appel d’observation à `roots/list` a reçu `-32601`, méthode inconnue. Le test a restauré le fichier d’origine octet pour octet. |
| Correctif de configuration | L’installateur et le diagnostic utilisent le profil `Claude-Data` sur un MSIX déjà initialisé. Le retrait traite aussi les entrées exactes ajoutées par AgentBridge dans les profils historiques. Le repli historique reste disponible. |
| Installation et distribution | 63 tests passent. Un essai standard silencieux du Setup a écrit dans `Claude-Data`, conservé octet pour octet une configuration historique distincte et retiré son entrée à la désinstallation. Le Setup portable expose onze outils. Un appel `batch_metadata` dans Codex a confirmé les tailles de l’interface, du serveur, du Setup et du MCPB, respectivement 8 089 482, 8 094 602, 22 873 057 et 28 974 635 octets. |

Le résultat sur les racines porte sur un lancement concluant de Claude Desktop en mode Chat, sans requête de modèle ni dossier personnel exposé par la sonde. Pour cette version de Claude, un dossier destiné aux outils AgentBridge peut être autorisé dans l’écran **Sécurité**. L’essai ne couvre ni Cowork, ni Claude Code, ni le premier lancement d’un profil Claude vierge. [Documentation du gestionnaire de serveurs MCP locaux](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

## Version 0.1.4 — Installation automatique et relevés de métadonnées

| Vérification sous Windows 11 x64 | Résultat du 28 novembre 2026 |
| --- | --- |
| Suite automatisée | 61 tests passent, avec Codex App Server 0.172.0 en profil isolé. Les tests couvrent la comparaison entre processus, les pages stables, la révocation et les configurations en conflit. |
| Setup standard | Une installation silencieuse du paquet final en profil temporaire a raccordé les trois clients détectés, sans action dans l’interface. Un raccordement Codex vers le portable 0.1.3 a migré vers le serveur installé, en conservant ses propres options. Les entrées JSON Claude et Cursor ont été préparées. La base AgentBridge comptait zéro autorisation permanente initiale. |
| Désinstallation standard | Le même essai a retiré le produit de la liste Windows, restauré le TOML Codex temporaire octet pour octet et retiré les entrées JSON ajoutées en conservant celles qui existaient auparavant. Le TOML Codex habituel a le même hachage avant et après l’essai. |
| Relevés dans Codex | Le serveur installé a relevé trois fichiers dans un dossier approuvé et retrouvé exactement un ajout, une modification et une suppression lors du deuxième relevé. La vue complète contient les trois fichiers présents. Un dossier non approuvé n’a reçu aucune racine. |
| Audit de livraison | Un appel `batch_metadata` à la 0.1.4 dans Codex a confirmé la taille de quatre artefacts. Interface 8 088 852 octets, serveur 8 093 972 octets, Setup 22 873 904 octets et extension Claude 28 974 110 octets. |
| Distribution | Setup vérifié aussi en extraction portable. Le SDK découvre onze outils, dont `compare_metadata`, sur le serveur de l’extension MCPB extraite. La prise en charge des racines par Claude Desktop reste à vérifier dans le client. |

Le scénario de comparaison a fait un premier relevé, une comparaison après les trois changements et une lecture de la vue complète. Le texte MCP de ces trois appels occupe respectivement 182, 405 et 589 octets. Le test mesure un seul scénario avec trois fichiers, via App Server sans tour de modèle. Les relevés comparent des tailles et dates de modification. Un changement qui conserve ces deux valeurs peut passer inaperçu. Le parcours d’une arborescence peut chevaucher des modifications de fichiers.

Le Setup déclare les entrées Claude et Cursor en configuration utilisateur. Les résultats de cette version couvrent leur écriture et leur retrait, ainsi que le catalogue MCP au SDK. L’approbation et la disponibilité dans un client restent soumises à ses propres réglages. [Configuration dans Claude Desktop](https://py.sdk.modelcontextprotocol.io/get-started/real-host/), [approbations dans Cursor](https://cursor.com/docs/mcp#tool-approval).

## Version 0.1.3 — Dossiers approuvés et inventaire Codex

| Vérification sous Windows 11 x64 | Résultat du 28 novembre 2026 |
| --- | --- |
| Suite automatisée | 55 tests passent, dont Codex App Server 0.172.0 en profil isolé. Le SDK vérifie aussi qu’un appel sans dossier de session ne reçoit aucune racine. |
| Interface et raccordement | L’interface empaquetée 0.1.3 affiche une autorisation explicite de lecture des métadonnées. Le raccordement depuis **Connexions** a enregistré le serveur compilé et le marqueur du profil isolé dans le TOML. Le hachage du TOML Codex habituel est identique avant et après les essais. |
| Accès automatique dans Codex | Le binaire enregistré depuis l’interface détecte le dossier approuvé de la session. Une seconde session, ouverte sur un dossier non approuvé, reçoit zéro racine alors que le `cwd` du serveur MCP pointe vers le dossier approuvé. Les deux sessions se terminent avec zéro autorisation persistante. |
| Audit de livraison dans Codex | Un appel `batch_metadata` au binaire 0.1.3 dans le dossier approuvé confirme la taille des quatre fichiers de livraison. Interface 8 075 489 octets, serveur 8 080 609 octets, Setup 22 862 233 octets et extension Claude 28 961 001 octets. Tâche clôturée avec succès, sans tour de modèle. |
| Paquets Windows et Claude | Extraction portable du Setup réussie avec dix outils. Archive MCPB contrôlée intégralement, 1 126 entrées, manifeste 0.1.3 et serveur identique au binaire Windows par SHA-256. Le SDK MCP découvre dix outils dans l’extension extraite et confirme l’absence de racines initiales. |
| Racines dans Claude Desktop | Vérification non concluante sur Claude Desktop 6.28899.6. Trois lancements de la sonde locale, dont un via le paquet MSIX, ont donné zéro requête `initialize` reçue. Les entrées de configuration temporaires ont été retirées. Le mécanisme `roots/list` reste vérifié avec le SDK MCP. |

Lorsque le client annonce `roots/list`, AgentBridge vérifie les racines locales de la session avec l’autorisation par profil. Le repli Codex utilise le dossier du tour transmis dans `codex/sandbox-state` et vérifie son approbation dans le profil enregistré. Les appels sans indication du dossier peuvent utiliser les autorisations manuelles. [Métadonnées de session dans Codex 0.172.0](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/mcp_tool_call.rs#L1028-L1085).

### Inventaire des sources avec GPT-6.2-Sol

Le serveur 0.1.3 compilé a inventorié les 13 modules Python de `agentbridge/` avec `search_files`. Le précontrôle sans modèle a comparé trois pages par vue, à cinq résultats maximum par page. Les chemins, leur ordre, le total, les exclusions et la fin de pagination concordent. Le texte cumulé passe de 1 673 à 489 octets, soit 70,8 % de moins sur les trois pages.

Quatre sessions Codex CLI 0.172.0 éphémères ont exécuté deux paires dans l’ordre `metadata`, `paths`, puis `paths`, `metadata`. Chaque session a utilisé GPT-6.2-Sol avec l’effort bas, une base temporaire, le cache AgentBridge désactivé et une page de 100 résultats au maximum. Pour chaque tour, le JSONL et le journal SQLite confirment un seul appel réussi à `agentbridge.search_files`. Les quatre réponses finales correspondent à l’inventaire local trié. [CSV des quatre essais](mesures/0.1.3-inventaire-tokens-codex.csv).

| Mesure | Vue `metadata` | Vue `paths` | Écart observé |
| --- | ---: | ---: | ---: |
| Inventaires vérifiés | 2 / 2 | 2 / 2 | 13 fichiers par essai |
| Appels MCP par inventaire | 1 | 1 | 0 |
| Octets de texte MCP par appel | 1 443 | 259 | −82,1 % |
| Durée médiane de bout en bout | 8,824 s | 6,949 s | −1,875 s |
| Tokens d’entrée en cache par essai | 14 976 | 14 976 | 0 |
| Tokens d’entrée hors cache, médiane | 15 776 | 15 259 | −517, soit −3,3 % |
| Tokens d’entrée et de sortie, médiane | 30 901 | 30 358 | −543, soit −1,8 % |

Les écarts de tokens totaux sont de −531 et −555 pour les deux paires. Les octets mesurent le texte UTF‑8 renvoyé par AgentBridge. Les tokens couvrent le tour complet, dont les instructions du client et la réponse du modèle. Les durées incluent le lancement de la CLI et le modèle. Deux paires sur un inventaire donnent une mesure de ce scénario. Le compte utilisé ne fournit aucune mesure de coût pour ces tours.

Commande à exécuter depuis les sources et le binaire empaqueté de la 0.1.3.

```powershell
uv run --locked python packaging\benchmark_codex.py --scope agentbridge --pattern '*.py' --pairs 2 --csv dist\0.1.3\banc-codex.csv
```

## Version 0.1.2 — Exports CSV et workflow validé

| Nouveau | Vérification |
| --- | --- |
| Export des tâches | Un CSV par export, une ligne par tâche. Les appels, erreurs, durées, octets, accès au cache, reprises déclarées et reprises du workflow sont exportés. Les tests couvrent les tâches ouvertes, le fichier vide, l’absence de chemins et d’identifiants, et la conservation du CSV précédent en cas d’échec d’écriture. |
| Export du banc | Deux lignes lorsque les deux variantes ont tourné. Le CSV conserve les mesures disponibles, indique si les résultats concordent et laisse les coûts et tokens inconnus vides. |
| Workflow `metadata_batch_v1` | Activation séparée par profil après comparaison avec les lectures unitaires, sur deux jeux temporaires. Réessai à l’unité des éléments en erreur, respect de la révocation et comptage des reprises dans SQLite. Aucun chemin demandé n’est stocké. |
| Interface Windows | Un essai de l’interface avec une base temporaire a exporté une tâche avec ses trois appels et les deux variantes du banc. L’écran Optimisation a activé, testé puis désactivé le workflow pour Codex. |
| Compatibilité de l’historique | Migration additive de la base 0.1.1 vérifiée, y compris lors d’ouvertures concurrentes. Les anciennes tâches restent exportables et leurs nouveaux compteurs commencent à zéro. |
| Audit des fichiers livrés | Le serveur 0.1.2 empaqueté a vérifié les quatre fichiers de sa distribution avec `run_workflow`. Un fichier volontairement absent a déclenché une reprise et une erreur persistante. Son export affiche une reprise du workflow, zéro reprise déclarée et aucun chemin personnel. |
| Codex et Cursor CLI | Codex a appelé `status` sur le binaire 0.1.2 dans un profil temporaire. Cursor CLI Windows 2026.11.22-e9042b2 a découvert les dix outils, dont `run_workflow`, après approbation de l’entrée MCP temporaire. Le test Cursor a demandé un catalogue d’outils, sans compte ni tour de modèle. [Documentation MCP de Cursor CLI](https://prod.cursor.com/docs/cli/mcp). |
| Distribution Windows x64 | Setup 0.1.2 vérifié en extraction portable sous Windows 11. Version et dix outils vérifiés. Le paquet Claude `.mcpb` a été extrait et son serveur testé au SDK. Le test dans l’application Claude Desktop est documenté pour la 0.1.1. |

Les 41 tests automatisés passent, dont le test Codex réel en profil isolé. La connexion depuis l’éditeur graphique Cursor reste à vérifier.

## Version 0.1.1 — Diagnostic des connexions

| Vérification | Résultat |
| --- | --- |
| Écran Connexions | Installation, configuration utilisateur, processus actifs et activation du profil sont affichés séparément. Le fichier `mcp.json` de Cursor reste visible même quand l’application est introuvable. |
| Diagnostic MCP local | Les profils Codex, Claude Desktop et Cursor découvrent chacun les neuf outils et répondent à `status`. Le diagnostic se déroule dans une base temporaire, avec zéro appel ajouté au journal utilisateur. |
| Suite de tests | 28 tests automatisés passent, dont le test réel Codex en profil temporaire. |
| Paquet Windows x64 | L’interface 0.1.1 s’ouvre avec une base temporaire. Le Setup 0.1.1 a passé l’extraction portable sous Windows 11. AgentBridge 0.1.1 a lui-même vérifié trois fichiers de sa distribution en un appel groupé, sans erreur. |

Les paquets 0.1.0 et 0.1.1 occupent des dossiers séparés. Les empreintes des fichiers de distribution de la 0.1.0 sont inchangées et son interface est restée ouverte pendant la validation. Le parcours d’installation standard a été vérifié sur la 0.1.0.

### Extension Claude Desktop 0.1.1, vérifiée le 23 novembre 2026

| Vérification | Résultat |
| --- | --- |
| Paquet MCPB | Manifeste conforme au schéma MCPB 0.3, 1 126 entrées contrôlées et binaire serveur identique au binaire de la distribution Windows. |
| Application Claude Desktop 6.28899.6 sous Windows | Import local réussi. Claude affiche **Running** dans les serveurs MCP locaux et propose **AgentBridge** dans le menu **Plugins** du chat. |
| Base SQLite et permissions | Le processus lancé par Claude partage la base utilisée par l’application AgentBridge. Aucun dossier n’était autorisé pour Claude pendant le test. |
| Catalogue d’outils | Un client du SDK MCP a découvert les neuf outils attendus et appelé `status` avec l’exécutable extrait par Claude. Aucun prompt de modèle envoyé. |
| Fin du test | Désinstallation de l’extension de test vérifiée dans Claude Desktop. |

Le dossier de travail autorisé par l’utilisateur a servi à une vérification de maintenance via AgentBridge dans Codex. Une recherche ciblée a inventorié les dix modules Python. Un appel groupé a vérifié six documents, fichiers de configuration ou artefacts de la version 0.1.1. L’audit du paquet Claude a ensuite vérifié le script de construction, le `.mcpb` et le binaire source dans un seul appel groupé. Les deux tâches ont été clôturées sans erreur. Ces audits ne constituent pas une nouvelle comparaison de performance.

## Version 0.1.0 — Couverture du MVP

| Fonction | Vérification |
| --- | --- |
| Application et quatre écrans Windows | Ouverture du binaire empaqueté et construction des quatre écrans avec une base temporaire. |
| Installation Windows x64 | Extraction portable vérifiée avec runtime embarqué et permissions initiales vides. Installation standard par utilisateur vérifiée dans un dossier temporaire, avec lancement réel depuis le raccourci du menu Démarrer. Le désinstalleur a retiré les binaires, le raccourci et l’entrée de désinstallation Windows. |
| MCP et Codex | Neuf outils MCP découverts. Initialisation, appel sans compte, erreurs et reconnexion vérifiés. Codex a appelé `status` depuis un profil temporaire avec le serveur source, le binaire compilé et le paquet installé via le Setup standard. |
| Claude Desktop et Cursor | Les extraits générés lancent le binaire MCP avec un client SDK indépendant. Neuf outils et isolation des autorisations vérifiés pour chaque profil. L’essai initial de Claude en profil isolé et par fichier JSON n’avait pas créé de session MCP. La validation 0.1.1 par extension est détaillée ci-dessus. Une configuration Cursor existe, mais son exécutable reste introuvable sur ce poste. |
| Sécurité | Refus des traversées et d’une jonction Windows, isolation par profil, réaction à la révocation en cours d’appel, suspension et effacement de l’historique couverts. |
| Optimisation et apprentissage | Sorties équivalentes, cache, pagination, erreurs de lot et détection de séquences dans des tâches distinctes couvertes. |

18 tests automatisés passent avec le test Codex activé. Vérification effectuée sous Windows 11 x64 (build 26300) avec Python 3.12.10. Sur Windows 10 x64, la compatibilité sera documentée à partir des retours utilisateurs. Les exécutables sont fournis sans signature de distribution.

## Banc local mesuré

Sur 180 fichiers fictifs, chaque variante recherche le même ensemble puis récupère les métadonnées de huit fichiers. La variante de référence fait une lecture par fichier et renvoie du JSON indenté. La variante optimisée utilise le cache, un appel groupé et du JSON compact. Les chiffres incluent les appels de début et de fin de tâche. Les métadonnées retournées ont été comparées intégralement.

| Mesure | Référence | Optimisée |
| --- | ---: | ---: |
| Tâches réussies / terminées | 12 / 12 | 12 / 12 |
| Appels aux outils | 132 | 48 |
| Taille UTF-8 du texte des outils | 29 196 octets | 23 388 octets |
| Réponses servies par le cache | 0 | 11 |
| Durée locale médiane par tâche | 106,75 ms | 38,48 ms |
| Erreurs / reprises | 0 / 0 | 0 / 0 |
| Tokens et coût par tâche réussie | Indisponibles | Indisponibles |

Sur cette exécution, le nombre d’appels a baissé de 63,6 % et la taille du texte de 19,9 %. Les durées incluent le code Python, les lectures de métadonnées et SQLite. Elles varient avec la machine et excluent la latence de Codex, du transport MCP et du modèle. Le scénario répète la même recherche pour mesurer le cache chaud.

## Cas réel — Inventaire des sources d’AgentBridge dans Codex

Le 22 novembre 2026, le serveur AgentBridge empaqueté a été utilisé via Codex App Server pour inventorier le dossier `agentbridge/` du projet lui-même. L’inventaire a vérifié que les neuf modules Python étaient présents et non vides. Ils totalisaient 71 154 octets. Le profil Codex et la base SQLite de mesure étaient temporaires. Les empreintes SHA-256 des sources étaient identiques avant et après l’essai.

Chaque variante a effectué cinq inventaires des mêmes fichiers, en alternant l’ordre des variantes. Chaque inventaire effectuait une recherche `*.py`, puis neuf appels `file_metadata` ou un seul appel `batch_metadata`. Le cache était désactivé et le JSON compact était utilisé dans les deux variantes. Le nombre d’appels inclut `task_open` et `task_close`. La découverte initiale du dossier était hors mesure.

| Mesure | Lecture unitaire | Lecture groupée |
| --- | ---: | ---: |
| Inventaires réussis | 5 / 5 | 5 / 5 |
| Appels MCP par inventaire | 12 | 4 |
| Durée médiane par inventaire via Codex App Server | 110,97 ms | 41,39 ms |
| Octets de texte par inventaire | 2 060 | 2 091 |
| Erreurs / reprises | 0 / 0 | 0 / 0 |

Les métadonnées des deux variantes étaient identiques. Le regroupement a réduit les appels de 66,7 % et la durée médiane de 62,7 % sur cette machine. Le texte des outils a augmenté de 31 octets par inventaire à cause de l’enveloppe de la réponse groupée. L’essai a déclenché des appels MCP dans Codex sans lancer de tour de modèle. Il mesure le parcours local, sans mesure de tokens ni de coût API.

## Cas réel avec modèle — Contrôle de la livraison 0.1.1

Le 23 novembre 2026, deux sessions Codex CLI éphémères ont contrôlé quatre fichiers réels de la 0.1.1. Les deux sessions ont utilisé GPT-6.2-Sol avec le même effort de raisonnement et un tour chacune. La consigne demandait de vérifier la présence et les tailles de `AgentBridge.exe`, `AgentBridgeMcp.exe`, `AgentBridge-Setup-x64.exe` et `AgentBridge-Claude.mcpb`. La référence appelait `file_metadata` pour chaque fichier. La variante groupée appelait `batch_metadata` une fois. Le cache local AgentBridge était désactivé dans les deux variantes.

| Mesure | Lecture unitaire | Lecture groupée |
| --- | ---: | ---: |
| Fichiers présents et de taille exacte | 4 / 4 | 4 / 4 |
| Appels MCP observés | 4 | 1 |
| Erreurs MCP | 0 | 0 |
| Durée de bout en bout, lancement CLI inclus | 11,199 s | 10,977 s |
| Texte des réponses MCP | 491 octets | 517 octets |
| Tokens d’entrée déclarés par Codex | 54 765 | 54 739 |
| Dont tokens d’entrée en cache côté modèle | 35 840 | 35 840 |
| Tokens de sortie déclarés par Codex | 197 | 193 |
| Total de tokens d’entrée et de sortie | 54 962 | 54 932 |

Les deux résultats correspondent à la taille relevée sur disque pour chacun des quatre fichiers. Le regroupement a réduit le nombre d’appels de 75 %. L’écart total de 30 tokens (environ 0,05 %) et l’écart de 0,222 s ont été observés sur une paire d’essais. Ils ne permettent pas d’établir un gain reproductible. Le compte ChatGPT utilisé pour l’essai n’a fourni aucune mesure de coût pour ces deux tours.

## Limites vérifiées

- La mesure couvre les appels reçus par les outils AgentBridge après validation des arguments. Le client peut exécuter d’autres opérations hors de ce périmètre. Les données de facturation, quotas et tokens ne figurent pas dans ces réponses MCP.
- Les séquences répétées recommandent des outils déterministes. La 0.1.2 permet la validation et la réutilisation du workflow intégré de métadonnées. Les réponses différentielles sont disponibles depuis la 0.1.4. La création automatique de nouveaux workflows et l’exécution par API d’applications ou interface Windows restent à développer.
- Le cache des métadonnées est propre à chaque processus et peut conserver un instantané pendant 12 secondes. L’arrêt d’urgence et les permissions sont lus dans SQLite. Une opération en cours qui détecte un changement de réglages écarte son résultat avant de le transmettre.
- Les autorisations sont propres aux profils configurés. La sécurité du compte Windows et du client reste applicable, notamment au partage des métadonnées avec le fournisseur du modèle lorsque le client le consulte.
