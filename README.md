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

Depuis la 1.0, demandez « combien de fichiers ont changé ? » pour obtenir les compteurs sans renvoyer tous les chemins. Pour garder une copie, ouvrez **Tableau de bord → Exporter un relevé (CSV)…**.

## Quel effet sur les tokens ?

Dans deux paires de conversations Codex de deux tours, demander les différences a réduit les **tokens totaux d’environ 12 %** sur le dossier de test. Le gain dépend du scénario. Les limites du chat et de l’abonnement restent définies par le fournisseur. [Résultats et limites](RAPPORT.md#deux-tours-successifs-dans-codex).

[Versions](https://github.com/djubg/AgentBridge/releases) · [Guide d’utilisation et de développement](docs/guide.md) · [Résultats et méthode](RAPPORT.md) · [Feuille de route](AGENTS.md)
