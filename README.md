# AgentBridge

AgentBridge aide Codex et d’autres clients MCP à retrouver des fichiers Windows et à suivre les changements d’un dossier. Il renvoie les chemins et les métadonnées des dossiers autorisés. Il fonctionne sans compte ni clé API supplémentaire.

## Installer sous Windows

1. [**Télécharger AgentBridge pour Windows x64**](https://github.com/djubg/AgentBridge/releases/latest/download/AgentBridge-Setup-x64.exe). Connectez-vous à GitHub avec un compte qui a accès au dépôt privé.
2. Lancez le Setup et gardez cochée l’option **Relier les clients IA installés et utiliser les dossiers déjà approuvés**.
3. Ouvrez un chat Codex dans un dossier déjà approuvé. Si Codex était ouvert pendant l’installation, relancez-le.

Dans Claude Desktop, autorisez le dossier une fois dans **AgentBridge → Sécurité** pour le profil **Claude Desktop**. Le [guide](docs/guide.md) couvre aussi l’extension Claude et les autres profils. L’installation et la mise à niveau ont été vérifiées sous Windows 11 x64.

## Reprendre le travail sur un dossier

> Avec AgentBridge, dis-moi uniquement quels fichiers ont été ajoutés, modifiés ou supprimés dans ce dossier. Si c’est le premier passage, crée un relevé de référence.

Dans le même dossier et avec le même profil, l’agent peut comparer les changements avec le dernier relevé disponible, y compris depuis un nouveau chat. Pour un inventaire, demandez les chemins seuls si les tailles et les dates ne vous servent pas.

## Quel effet sur les tokens ?

| Essai Codex | Résultat mesuré |
| --- | --- |
| Inventaire de 13 fichiers, chemins seuls | Médiane de **30 901 à 30 358 tokens** par tour sur deux paires (−1,8 %). |
| Relevé de 72 fichiers avec trois changements | **7 312 à 320 octets** de réponse MCP. Sur deux paires, le total déclaré par Codex a baissé de 10 tokens puis augmenté de 15 617. |

Des réponses plus courtes réduisent les données de fichiers envoyées au chat. Les limites du chat et de l’abonnement restent définies par le fournisseur. L’économie totale dépend du scénario et reste à mesurer dans Claude.

[Versions](https://github.com/djubg/AgentBridge/releases) · [Guide d’utilisation et de développement](docs/guide.md) · [Résultats et méthode](RAPPORT.md) · [Feuille de route](AGENTS.md)
