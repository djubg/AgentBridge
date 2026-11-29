# AgentBridge

## Suivi des phases

À la fin de chaque phase, présenter un tableau en français avec les validations et les améliorations, leur statut et les résultats vérifiés. Indiquer la première action de la phase suivante et mettre à jour le tableau dans ce fichier. Consulter ce suivi au début de chaque reprise.

Utiliser AgentBridge pour les vérifications de métadonnées utiles à sa propre maintenance. Consigner les résultats réels avec leur scénario, le nombre d’essais et les limites de la mesure dans `RAPPORT.md` avant de les citer publiquement.

En développement, relever le sous-dossier concerné avant et après l’intervention si les métadonnées sont utiles. Demander les compteurs pour un bilan, les différences pour identifier les fichiers, et réserver le relevé complet aux inventaires. Vérifier ensuite les modifications avec Git et les tests concernés.

## État au 28 novembre 2026

| Phase | Type | Tâche | Statut | Résultat ou critère de validation |
| --- | --- | --- | --- | --- |
| 1 · MVP | Validation | Application Windows, serveur MCP et démo Codex | Terminée | 18 tests passent. Le chat Codex a trouvé 4 CSV et clôturé la tâche sans erreur. |
| 2 · Distribution | Validation | Installation standard sous Windows 11 | Terminée | Setup par utilisateur, lancement depuis le menu Démarrer, appel à `status` par Codex en profil de test, puis retrait des fichiers, du raccourci et de l’entrée de désinstallation. |
| 2 · Intégrations | Validation | Claude Desktop | Terminée en 0.1.1 | Extension `.mcpb` importée sur Claude Desktop 6.28899.6 sous Windows. Serveur affiché actif, visible dans les plugins du chat et connecté à la base locale. Neuf outils vérifiés au SDK avec le binaire installé, sans prompt. Extension de test retirée. |
| 2 · Intégrations | Validation | Cursor CLI sous Windows | Terminée en 0.1.2 | La CLI officielle découvre dix outils après approbation dans un profil temporaire, sans compte ni tour de modèle. |
| 2 · Intégrations | Validation | Cursor Desktop | Hors feuille de route active | Cursor Desktop n’est pas installé chez l’utilisateur. La validation CLI déjà réalisée reste documentée. |
| 2 · Distribution | Compatibilité | Windows 10 x64 | Sur retours utilisateurs | À la demande de l’utilisateur, aucun test interne Windows 10 n’est prévu. Documenter les versions et les résultats à partir des retours reçus. |
| 2 · Intégrations | Amélioration | Diagnostic des clients | Terminée en 0.1.1 | Installation, configuration et processus MCP distincts. Le bouton de diagnostic découvre neuf outils pour chacun des trois profils. |
| 2 · Distribution | Validation | Paquet 0.1.1 | Terminée en portable | Interface, installateur en extraction portable et audit MCP des fichiers livrés vérifiés. La distribution 0.1.0 reste disponible. |
| 2 · Distribution | Validation | Extension Claude 0.1.1 | Terminée | Paquet `dist/0.1.1/AgentBridge-Claude.mcpb` validé et audité via AgentBridge. Script dans `packaging/build_claude.py`. |
| 2 · Distribution | Validation | Paquet 0.1.2 | Terminée en portable | Windows x64, Setup et extension Claude reconstruits dans `dist/0.1.2`. Dix outils vérifiés et quatre fichiers de distribution audités par AgentBridge lui-même. |
| 3 · Mesure | Validation | Inventaire des sources du projet via Codex App Server | Terminée | 9 modules réels, 5 essais par variante, mêmes métadonnées. 12 → 4 appels et médiane 110,97 → 41,39 ms. Voir `RAPPORT.md`. |
| 3 · Mesure | Validation | Comparer une tâche de maintenance avec un tour de modèle | Terminée | Deux sessions GPT-6.2-Sol sur les 4 fichiers de la 0.1.1. Résultats identiques, 4 → 1 appels MCP, 54 962 → 54 932 tokens. Une paire d’essais et aucun coût disponible. |
| 3 · Mesure | Amélioration | Rapports exportables | Terminée en 0.1.2 | Export CSV des tâches et du banc depuis l’interface, sans contenu de fichiers ni chemins personnels, avec reprise du workflow séparée des reprises déclarées. |
| 4 · Workflows | Amélioration | Réutiliser un workflow validé | Terminée en 0.1.2 | `metadata_batch_v1` testé sur deux jeux de fichiers et activable par profil. `run_workflow` relit à l’unité les éléments en erreur et garde le contrôle des permissions. |
| 2 · Distribution | Validation | Paquet Windows et extension Claude 0.1.3 | Terminée | Interface, serveur, Setup portable et MCPB vérifiés. Quatre artefacts audités par AgentBridge dans Codex. |
| 2 · Intégrations | Amélioration | Dossiers de travail approuvés | Terminée pour Codex et testée au SDK MCP | Profil temporaire créé depuis l’interface, accès automatique validé et dossier non approuvé refusé malgré un `cwd` MCP fixé au dossier approuvé. |
| 3 · Mesure | Validation | Comparaison des vues de recherche avec GPT-6.2-Sol | Terminée | Deux paires alternées, 13 modules identiques, un appel par essai. 1 443 → 259 octets MCP et médianes de 30 901 → 30 358 tokens totaux. Voir `RAPPORT.md`. |
| 4 · Workflows | Amélioration | Comparer automatiquement les relevés d’un dossier | Terminée en 0.1.4 | Relevés locaux repris entre sessions. Le serveur installé dans Codex a retrouvé un ajout, une modification et une suppression, puis fourni la vue complète. |
| 2 · Distribution | Amélioration | Raccordement automatique à l’installation | Terminée en 0.1.4 | Setup standard silencieux testé sur trois profils isolés. Migration du portable dans Codex, déclaration Claude et Cursor, zéro autorisation permanente et retrait vérifié. |
| 2 · Distribution | Validation | Paquet Windows et extension Claude 0.1.4 | Terminée | 61 tests passent. Setup standard et portable, onze outils au SDK, audit de quatre artefacts via le serveur installé dans Codex. Voir `RAPPORT.md`. |
| 2 · Intégrations | Amélioration | Diagnostic des dossiers de session dans Connexions | Terminée en 0.1.6 | Claude Desktop réel affiche sa configuration active, un processus et l’absence de capacité d’annonce. Le compteur revient à zéro après fermeture. 66 tests passent. |
| 3 · Mesure | Validation | Comparer les vues des relevés dans Codex | Terminée en 0.1.6 | Deux scénarios sur 240 fichiers, cinq paires chacun. 98,7 % de texte MCP en moins pour 3 changements et 75,9 % pour 120. Mesure sans modèle. |
| 2 · Distribution | Validation | Cycle standard Windows 11 x64 | Terminée | Un cycle 0.1.5 → 0.1.6 préserve les réglages, l’autorisation, la tâche et le relevé. Le retrait préserve la base et retire les raccordements gérés. |
| 3 · Mesure | Validation | Tokens des relevés différentiels dans Codex | Terminée | Quatre tours sur 72 fichiers. 7 312 → 320 octets MCP. Écarts de −10 et +15 617 tokens totaux, économie non établie. |
| 2 · Distribution | Amélioration | Simplifier le dépôt GitHub | Terminée | Le README donne accès au Setup 0.1.6, à une consigne à essayer et aux mesures. Les détails d’utilisation et de construction sont dans le guide. |

## Feuille de route — Réduire les tokens dans Codex

Le contrôle de livraison a réduit les appels MCP de 4 à 1. Sur cette paire d’essais, l’écart total a été de 30 tokens. L’inventaire 0.1.3 et le relevé 0.1.6 mesurent l’effet de réponses plus courtes sur des tours Codex. Voir `RAPPORT.md` pour les résultats.

| Priorité | Type | Version prévue | Tâche | Critère de validation |
| --- | --- | --- | --- | --- |
| 1 | Amélioration | 0.1.3 | Vue « chemins seuls » dans la recherche MCP, à sélectionner quand seules les listes de fichiers sont nécessaires. | Mêmes fichiers et pagination vérifiée. Moins d’octets dans les réponses. Le mode complet reste disponible pour les tâches qui demandent tailles et dates. |
| 2 | Ajout | 0.1.3 | Comparaison reproductible dans Codex et export des mesures de l’essai. | Exécuter la même tâche réelle avec les réponses détaillées et avec les chemins seuls, en alternant l’ordre. Vérifier les résultats et relever les octets, les appels, la durée, les tokens totaux et les tokens d’entrée hors cache lorsque Codex les expose. |
| 3 | Validation | 0.1.3 | Utiliser la version recompilée dans Codex pour la maintenance d’AgentBridge. | Effectuer un inventaire du projet et un contrôle de livraison. Réserver la vue courte aux cas où les détails sont inutiles. Documenter chaque gain observé et la méthode. |
| 4 | Ajout | 0.1.4 | Comparer deux relevés de métadonnées pour lister les changements. | Ajout, modification, suppression et lecture complète vérifiés via Codex sur un dossier déjà approuvé. |

### Reprise 0.1.3 — 28 novembre 2026

| Tâche | Statut | Résultat vérifié ou prochaine étape |
| --- | --- | --- |
| Vue `search_files(view="paths")` | Terminée | Deux vues et pagination validées sur le binaire. 13 modules, trois pages par vue au précontrôle. |
| Dossiers de travail automatiques | Terminée dans Codex | Enregistrement du profil testé depuis l’interface. Codex fournit le dossier de session. L’essai App Server refuse la racine dans le dossier non approuvé même avec un `cwd` MCP qui pointe vers le dossier approuvé. |
| Claude et autres hôtes MCP | Mécanisme `roots/list` testé avec le SDK | Claude Desktop 6.28899.6 : trois lancements, zéro requête d’initialisation reçue par la sonde. La capacité reste à vérifier dans un chat Claude avec une extension de test chargée. |
| Banc Codex | Terminé | Deux paires alternées vérifiées dans le JSONL et SQLite. Résultats et limites dans `RAPPORT.md`. Mesures dans `dist/0.1.3/banc-codex.csv`. |
| Distribution | 0.1.3 compilée et vérifiée | Interface, Setup en extraction portable, MCPB et audit de quatre fichiers. Raccordement 0.1.3 testé dans un profil isolé. |

Les 55 tests source passent avec le test Codex réel isolé activé. Le profil Codex habituel conserve son raccordement existant. Les compteurs Codex mesurent l’ensemble du tour de modèle. Les résultats de la 0.1.3 concernent l’inventaire testé.

### Livraison 0.1.4 — 28 novembre 2026

| Tâche | Statut | Résultat vérifié |
| --- | --- | --- |
| Comparaison `compare_metadata` | Terminée | Le premier appel enregistre la référence. Les suivants signalent les différences et permettent de demander le relevé complet. Vérifié au SDK et dans Codex, avec zéro racine pour le dossier non approuvé. |
| Automatisation après installation | Terminée pour Codex, configuration prête pour Claude et Cursor | Un Setup standard a raccordé les trois clients, migré le portable dans Codex et gardé zéro droit permanent. La désinstallation a restauré les réglages antérieurs vérifiés. |
| Distribution 0.1.4 | Terminée | Setup, bundle portable et MCPB dans `dist/0.1.4`. 61 tests, onze outils et audit de livraison dans Codex. |

### Bilan de livraison 1.0.0 — 29 novembre 2026

| Priorité | Type | Mission | Statut | Critère de fin |
| --- | --- | --- | --- | --- |
| 1 | Mesure | Mesurer la reprise du même dossier sur plusieurs tours Codex | Terminée | Huit tours vérifiés. −12,14 % et −12,02 % de tokens totaux sur les deux paires. Rapport et CSV par tour. |
| 2 | Amélioration | Réduire les réponses de métadonnées | Terminée | Vue compteurs et curseur pour reprendre les chemins. Sur 120 changements, 5 887 → 184 octets et 2 → 1 appels lorsque seuls les compteurs sont demandés. |
| 3 | Compatibilité | Vérifier la reprise et documenter les clients MCP | Terminée avec limites | Reprise automatique entre deux chats Codex. Claude et Cursor vérifiés au SDK avec autorisation manuelle. Limites du mode Chat Claude et couverture Cursor détaillées dans le guide. |
| 4 | Ajout | Exporter les relevés | Terminé | Deux CSV vérifiés depuis le tableau de bord. Relevé complet et différences exportables, y compris depuis un ancien relevé. |
| 5 | Distribution | Décider de la signature Windows | Arbitrage terminé | Setup privé sans Authenticode, avec empreintes SHA-256 publiées. La signature reconnue reste tributaire d’un certificat de signature approuvé. |
| 6 | Livraison | Distribuer la 1.0.0 sur GitHub | Validée | Cycle Windows 0.1.6 → 1.0.0, extraction portable, extension Claude et 69 tests vérifiés. Setup, MCPB et SHA-256 dans la [version privée](https://github.com/djubg/AgentBridge/releases/tag/v1.0.0). |

### Mesure et usage en développement — 29 novembre 2026

| Type | Mission | Statut | Résultat vérifié |
| --- | --- | --- | --- |
| Mesure | Comparer compteurs et différences sur le dépôt | Terminée | Huit tours Codex sur deux changements de révision. 1 759 → 361 octets sur deux tours. Écarts de −0,71 % et −0,49 % de tokens totaux. Quatre reprises des chemins vérifiées. |
| Usage | Utiliser AgentBridge pour développer AgentBridge | Mis en pratique | Métadonnées de sept fichiers contrôlées en lot. La 1.0.0 a identifié l’édition de `docs/guide.md` sur le dépôt de travail. |

Première action de la phase suivante. Relever une nouvelle intervention de code sur le dossier concerné et utiliser les différences pour contrôler les fichiers touchés. Cursor Desktop reste hors du plan actif. Windows 10 reste couvert par les retours utilisateurs.
