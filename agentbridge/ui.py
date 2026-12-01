"""Interface Windows et icône de notification."""

import sqlite3
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from pathlib import Path
from queue import Empty, SimpleQueue
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .benchmark import demo_folder, run_benchmark
from .connection import client_config_status, config_snippet, connect_codex, detect_clients, disconnect_codex
from .probe import probe_local
from .reporting import export_benchmark, export_snapshot, export_tasks, list_snapshots
from .store import CLIENTS, BridgeError, Store, auto_workspace_setting
from .ui_text import translate

BG = "#0d131b"
SURFACE = "#151f2b"
LINE = "#243444"
FG = "#eef4f7"
MUTED = "#b2c1cf"
ACCENT = "#5fdec4"
WARN = "#f8aaab"
FONT = "Segoe UI"

PROMPT = ("Utilise les outils MCP AgentBridge. Appelle allowed_roots et identifie le dossier de démonstration autorisé. "
          'Crée son premier relevé avec compare_metadata et view="counts". Résume le nombre de fichiers.')

LANGUAGES = ("English", "Français")

WORKSPACE_DETAILS = {
    "pending": "État des dossiers inconnu",
    "waiting": "En attente d’un appel pour vérifier les dossiers",
    "unsupported": "Le client n’annonce pas la capacité des dossiers de session",
    "empty": "Aucun dossier transmis par le client",
    "rejected": "Dossiers transmis non utilisables ou non approuvés",
    "query_failed": "La demande de dossiers au client a échoué",
    "ready": "Dossiers de session acceptés",
}


def workspace_detail(client: str, options: dict, observations: dict[str, int], manual: int, *, tr) -> str:
    if not options:
        return tr("Vérification de l’accès aux dossiers…")
    heading = "Accès aux dossiers"
    if options["paused"]:
        state = tr("Accès suspendu par l’arrêt d’urgence")
    elif not options[f"enabled_{client}"]:
        state = tr("Ce profil est suspendu")
    elif not options[auto_workspace_setting(client)]:
        state = tr("Accès automatique aux dossiers désactivé")
    elif not observations:
        state = tr("Aucun processus MCP actif observé")
    else:
        heading = "Dossiers de session, dernier état observé"
        if sum(observations.values()) == 1:
            state = tr(WORKSPACE_DETAILS.get(next(iter(observations)), WORKSPACE_DETAILS["pending"]))
        else:
            state = " · ".join(f"{count} × {tr(WORKSPACE_DETAILS.get(code, WORKSPACE_DETAILS['pending']))}"
                               for code, count in observations.items())
    manual_label = tr("autorisation manuelle" if manual == 1 else "autorisations manuelles")
    return f"{tr(heading)} · {state}\n{manual} {manual_label}"


class App:
    def __init__(self, root: tk.Tk, store: Store):
        self.root = root
        self.store = store
        self.saved_french = self.french = bool(store.settings()["ui_french"])
        self.tr = partial(translate, french=self.french)
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.pending = None
        self.probe_job = None
        self.benchmark_job = None
        self.benchmark_report = None
        self.export_job = None
        self.workflow_job = None
        self.tray = None
        self.tray_ready = False
        self.events = SimpleQueue()
        self.pages = {}
        self.nav = {}
        self.profile = tk.StringVar(value=CLIENTS["codex"])
        self.status = tk.StringVar()
        self.banner = tk.StringVar(value="")
        self.options = {}
        self.selected_page = "dashboard"
        self.root.title("AgentBridge")
        self.root.geometry("1060x730")
        self.root.minsize(910, 650)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)
        self.style()

        rail = tk.Frame(root, bg=SURFACE, width=190)
        rail.grid(row=0, column=0, sticky="ns")
        rail.grid_propagate(False)
        tk.Label(rail, text="AgentBridge", bg=SURFACE, fg=FG, font=(FONT, 19, "bold"), anchor="w").pack(
            fill="x", padx=19, pady=(26, 4))
        tk.Label(rail, text=self.tr("Pont MCP local"), bg=SURFACE, fg=ACCENT, font=(FONT, 10), anchor="w").pack(
            fill="x", padx=20, pady=(0, 30))
        content = ttk.Frame(root, padding=(24, 18))
        content.grid(row=0, column=1, sticky="nsew")
        content.columnconfigure(0, weight=1)
        content.rowconfigure(1, weight=1)
        self.heading = ttk.Label(content, style="Title.TLabel")
        self.heading.grid(row=0, column=0, sticky="w", pady=(0, 11))
        ttk.Label(content, textvariable=self.banner, style="Muted.TLabel", wraplength=650).grid(
            row=2, column=0, sticky="ew", pady=(8, 0))

        for key, caption, build in (("dashboard", "Tableau de bord", self.dashboard),
                                    ("connections", "Connexions", self.connections),
                                    ("optimization", "Optimisation", self.optimizer),
                                    ("security", "Sécurité", self.security)):
            button = tk.Button(rail, text=self.tr(caption), command=lambda page=key: self.show(page), bg=SURFACE, fg=FG,
                               activebackground=LINE, activeforeground=FG, relief="flat", bd=0, anchor="w",
                               highlightthickness=1, highlightbackground=SURFACE, highlightcolor=ACCENT,
                               padx=10, pady=10, font=(FONT, 11))
            button.pack(fill="x", padx=12, pady=2)
            self.nav[key] = button
            frame = ttk.Frame(content)
            frame.grid(row=1, column=0, sticky="nsew")
            self.pages[key] = frame
            build(frame)

        ttk.Label(rail, text=f"Version {__version__}", style="Rail.TLabel").pack(side="bottom", pady=(0, 18))
        language = ttk.Combobox(rail, state="readonly", values=LANGUAGES, width=14)
        language.current(int(self.french))
        language.bind("<<ComboboxSelected>>", self.save_language)
        language.pack(side="bottom", pady=(2, 14))
        ttk.Label(rail, text=self.tr("Langue"), style="Rail.TLabel").pack(side="bottom")
        self.show("dashboard")
        self.setup_tray()
        self.poll()

    def style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=FG, font=(FONT, 10), bordercolor=LINE,
                        lightcolor=LINE, darkcolor=LINE, troughcolor=SURFACE, focuscolor=ACCENT)
        style.configure("Title.TLabel", font=(FONT, 24, "bold"))
        style.configure("Heading.TLabel", font=(FONT, 13, "bold"))
        style.configure("Muted.TLabel", foreground=MUTED)
        style.configure("Rail.TLabel", foreground=MUTED, background=SURFACE)
        style.configure("TButton", padding=(10, 7), background=LINE)
        style.map("TButton", background=[("active", "#345063"), ("disabled", SURFACE)],
                  foreground=[("disabled", MUTED)])
        style.configure("Accent.TButton", background=ACCENT, foreground=BG)
        style.map("Accent.TButton", background=[("active", "#96efd9"), ("disabled", SURFACE)])
        style.configure("Danger.TButton", background="#532831", foreground=WARN)
        style.map("Danger.TButton", background=[("active", "#793743")])
        style.configure("TCombobox", fieldbackground=SURFACE, selectbackground=SURFACE, selectforeground=FG)
        style.map("TCombobox", fieldbackground=[("readonly", SURFACE)], foreground=[("readonly", FG)])
        style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=FG, rowheight=27)
        style.configure("Treeview.Heading", background=LINE, foreground=FG, padding=(5, 6))
        style.map("Treeview", background=[("selected", "#285364")], foreground=[("selected", FG)])

    def show(self, page):
        self.selected_page = page
        self.heading.configure(text=self.nav[page].cget("text"))
        self.pages[page].tkraise()
        for name, button in self.nav.items():
            button.configure(bg=LINE if name == page else SURFACE, fg=ACCENT if name == page else FG)
        self.banner.set("")
        self.refresh()
        if page == "connections":
            self.diagnose()
        if page == "security":
            self.refresh_grants()

    def table(self, parent, columns, height=7, row=None):
        frame = ttk.Frame(parent)
        if row is None:
            frame.pack(fill="both", expand=True, pady=(7, 4))
        else:
            frame.grid(row=row, column=0, columnspan=4, sticky="nsew", pady=(7, 4))
        tree = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings", height=height,
                            selectmode="browse")
        for key, caption, width in columns:
            tree.heading(key, text=caption, anchor="w")
            tree.column(key, width=width, minwidth=min(width, 60), stretch=(key == columns[-1][0]))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        return tree

    @staticmethod
    def replace_rows(tree, rows):
        old = [(item, tuple(str(value) for value in tree.item(item, "values"))) for item in tree.get_children()]
        new = [(str(item), tuple(str(value) for value in values)) for item, values in rows]
        if old == new:
            return
        chosen = tree.selection()
        top = tree.yview()[0]
        tree.delete(*tree.get_children())
        for item, values in new:
            tree.insert("", "end", iid=item, values=values)
        tree.selection_set([item for item in chosen if tree.exists(item)])
        tree.yview_moveto(top)

    def dashboard(self, page):
        ttk.Label(page, textvariable=self.status, style="Heading.TLabel", wraplength=660).pack(anchor="w", pady=(3, 14))
        cards = ttk.Frame(page)
        cards.pack(fill="x", pady=(0, 14))
        self.metrics_text = {}
        for index, (key, label) in enumerate((("tasks", self.tr("Tâches observées")), ("success", self.tr("Réussite déclarée")),
                                              ("calls", self.tr("Appels · erreurs")), ("saved", self.tr("Octets de mise en forme évités")))):
            card = tk.Frame(cards, bg=SURFACE, highlightbackground=LINE, highlightthickness=1)
            card.grid(row=index // 2, column=index % 2, sticky="nsew", padx=(0, 9), pady=(0, 8))
            cards.columnconfigure(index % 2, weight=1, uniform="card")
            value = tk.StringVar(value="—")
            self.metrics_text[key] = value
            tk.Label(card, text=label, bg=SURFACE, fg=MUTED, font=(FONT, 10)).pack(anchor="w", padx=13, pady=(9, 1))
            tk.Label(card, textvariable=value, bg=SURFACE, fg=ACCENT, font=(FONT, 17, "bold")).pack(
                anchor="w", padx=13, pady=(0, 8))
        self.detail = ttk.Label(page, style="Muted.TLabel", wraplength=660)
        self.detail.pack(anchor="w", pady=(0, 5))
        ttk.Label(page, text=self.tr("Tokens, coût API, abonnement, quota et temps économisé en session : indisponibles via MCP."),
                  style="Muted.TLabel", wraplength=660).pack(anchor="w", pady=(0, 13))
        exports = ttk.Frame(page)
        exports.pack(anchor="w", pady=(0, 11))
        ttk.Button(exports, text=self.tr("Exporter les tâches (CSV)…"),
                   command=lambda: self.save_csv(self.tr("agentbridge-taches.csv"), export_tasks, self.store)).pack(
            side="left", padx=(0, 6))
        ttk.Button(exports, text=self.tr("Exporter un relevé (CSV)…"), command=self.choose_snapshot).pack(side="left")
        ttk.Label(page, text=self.tr("Appels récents"), style="Heading.TLabel").pack(anchor="w")
        self.activity = self.table(page, (("at", self.tr("Heure"), 75), ("client", self.tr("Application"), 110), ("tool", self.tr("Outil"), 147),
                                          ("ok", self.tr("Résultat"), 70), ("ms", self.tr("Durée"), 65), ("bytes", self.tr("Octets"), 70)))

    def connections(self, page):
        ttk.Label(page, text=self.tr("Chaque client lance ses processus MCP. Le test local vérifie cette version d’AgentBridge."),
                  style="Muted.TLabel", wraplength=650).pack(anchor="w", pady=(3, 7))
        self.client_table = self.table(page, (("name", self.tr("Application"), 130), ("detected", self.tr("Installation"), 113),
                                             ("config", self.tr("Configuration MCP"), 179), ("active", self.tr("Processus actifs"), 119),
                                             ("profile", self.tr("Profil"), 94)), height=4)
        self.client_table.bind("<<TreeviewSelect>>", self.select_connection)
        config = ttk.Frame(page)
        config.pack(fill="x", pady=(8, 8))
        ttk.Button(config, text=self.tr("Connecter Codex…"), style="Accent.TButton",
                   command=lambda: self.change_codex(True)).pack(side="left", padx=(0, 6))
        ttk.Button(config, text=self.tr("Déconnecter Codex…"), command=lambda: self.change_codex(False)).pack(side="left", padx=(0, 6))
        ttk.Button(config, text=self.tr("Actualiser"), command=self.diagnose).pack(side="left")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(6, 6))
        profile = self.profile_choice(row)
        profile.pack(side="left", padx=(0, 6))
        profile.bind("<<ComboboxSelected>>", self.select_profile)
        ttk.Button(row, text=self.tr("Afficher la configuration"), command=self.show_config).pack(side="left", padx=(0, 6))
        ttk.Button(row, text=self.tr("Activer / suspendre"), command=self.toggle_profile).pack(side="left", padx=(0, 6))
        self.probe_button = ttk.Button(row, text=self.tr("Tester le MCP local"), command=self.start_probe)
        self.probe_button.pack(side="left")
        helper = ttk.Frame(page)
        helper.pack(fill="x", pady=(8, 0))
        ttk.Button(helper, text=self.tr("Autoriser un dossier…"), command=lambda: self.show("security")).pack(side="left", padx=(0, 6))
        ttk.Button(helper, text=self.tr("Créer un dossier de démonstration…"), command=self.demo).pack(side="left", padx=(0, 6))
        ttk.Button(helper, text=self.tr("Copier le prompt de relevé"), command=lambda: self.copy(self.tr(PROMPT))).pack(side="left")
        self.diagnostics_label = ttk.Label(page, style="Muted.TLabel", wraplength=660)
        self.diagnostics_label.pack(anchor="w", pady=(10, 0))
        self.workspace_label = ttk.Label(page, style="Muted.TLabel", wraplength=660)
        self.workspace_label.pack(anchor="w", pady=(4, 0))
        self.probe_label = ttk.Label(page, style="Muted.TLabel", wraplength=660)
        self.probe_label.pack(anchor="w", pady=(4, 0))
        self.detected = {}
        self.client_diagnostics = {}
        self.connection_options = {}
        self.session_diagnostics = {}
        self.connection_grants = {}

    def optimizer(self, page):
        for key, label in (("cache", self.tr("Cache local des listes et recherches (12 s)")),
                           ("compact", self.tr("JSON compact dans les réponses MCP")),
                           ("learning", self.tr("Apprendre les séquences d’outils observées"))):
            value = tk.BooleanVar()
            self.options[key] = value
            ttk.Checkbutton(page, text=label, variable=value, command=lambda name=key: self.save_option(name)).pack(
                anchor="w", pady=5)
        toolbar = ttk.Frame(page)
        toolbar.pack(fill="x", pady=(7, 5))
        ttk.Button(toolbar, text=self.tr("Invalider le cache"), command=lambda: self.action(self.store.clear_cache, self.tr("Cache invalidé."))).pack(
            side="left", padx=(0, 6))
        self.benchmark_button = ttk.Button(toolbar, text=self.tr("Lancer le banc local"), command=self.run_benchmark)
        self.benchmark_button.pack(side="left", padx=(0, 6))
        self.benchmark_export = ttk.Button(toolbar, text=self.tr("Exporter le banc (CSV)…"), state="disabled",
                                            command=self.save_benchmark)
        self.benchmark_export.pack(side="left")
        self.benchmark_result = ttk.Label(page, style="Muted.TLabel", wraplength=645)
        self.benchmark_result.pack(anchor="w", pady=(3, 11))
        ttk.Label(page, text=self.tr("Workflow · Métadonnées par lot v1"), style="Heading.TLabel").pack(anchor="w")
        workflow_row = ttk.Frame(page)
        workflow_row.pack(fill="x", pady=(5, 2))
        workflow_profile = self.profile_choice(workflow_row)
        workflow_profile.pack(side="left", padx=(0, 6))
        workflow_profile.bind("<<ComboboxSelected>>", lambda _event: self.refresh_workflow())
        self.workflow_button = ttk.Button(workflow_row, command=self.change_workflow)
        self.workflow_button.pack(side="left")
        self.workflow_status = ttk.Label(page, style="Muted.TLabel", wraplength=645)
        self.workflow_status.pack(anchor="w", pady=(2, 12))
        ttk.Label(page, text=self.tr("Séquences répétées"), style="Heading.TLabel").pack(anchor="w")
        ttk.Label(page, text=self.tr("Deux tâches déclarées réussies au minimum. Les séquences sont des suggestions."),
                  style="Muted.TLabel", wraplength=645).pack(anchor="w", pady=(4, 0))
        self.workflows = self.table(page, (("client", self.tr("Application"), 125), ("count", self.tr("Tâches"), 65), ("pair", self.tr("Enchaînement"), 315)))
        ttk.Label(page, text=self.tr("Pour plusieurs lectures de métadonnées, utilisez batch_metadata. Les erreurs du lot sont indiquées par chemin."),
                  style="Muted.TLabel", wraplength=645).pack(anchor="w", pady=(6, 0))

    def security(self, page):
        ttk.Label(page, text=self.tr("Permissions de lecture des métadonnées, par application. Choisissez un dossier dédié."),
                  style="Muted.TLabel", wraplength=645).pack(anchor="w", pady=(3, 8))
        row = ttk.Frame(page)
        row.pack(fill="x")
        profile = self.profile_choice(row)
        profile.pack(side="left", padx=(0, 6))
        profile.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        ttk.Button(row, text=self.tr("Autoriser un dossier…"), command=self.grant).pack(side="left", padx=(0, 6))
        ttk.Button(row, text=self.tr("Révoquer la sélection"), command=self.revoke).pack(side="left")
        self.auto_workspace = tk.BooleanVar(value=False)
        ttk.Checkbutton(page, text=self.tr("Autoriser la lecture des métadonnées des dossiers de travail approuvés pour ce profil"),
                        variable=self.auto_workspace, command=self.save_auto_workspace).pack(anchor="w", pady=(8, 0))
        ttk.Label(page, text=self.tr("Les dossiers reconnus pour la session sont visibles par l’outil allowed_roots."),
                  style="Muted.TLabel", wraplength=645).pack(anchor="w", pady=(2, 3))
        self.grant_table = self.table(page, (("id", "ID", 55), ("client", self.tr("Application"), 130), ("path", self.tr("Dossier autorisé"), 350)))
        controls = ttk.Frame(page)
        controls.pack(fill="x", pady=(10, 3))
        self.pause_button = ttk.Button(controls, style="Danger.TButton")
        self.pause_button.pack(side="left", padx=(0, 7))
        ttk.Button(controls, text=self.tr("Effacer l’historique…"), command=self.erase).pack(side="left")
        ttk.Label(page, text=self.tr("Le journal conserve les mesures et les noms des outils. Les arguments et les réponses ne sont pas stockés."),
                  style="Muted.TLabel", wraplength=645).pack(anchor="w", pady=(7, 0))

    def profile_choice(self, parent):
        return ttk.Combobox(parent, state="readonly", values=list(CLIENTS.values()), textvariable=self.profile, width=16)

    def client(self):
        return next(key for key, name in CLIENTS.items() if name == self.profile.get())

    def select_connection(self, _event):
        selection = self.client_table.selection()
        if selection:
            self.profile.set(CLIENTS[selection[0]])
            self.connection_detail()

    def select_profile(self, _event):
        client = self.client()
        if self.client_table.exists(client):
            self.client_table.selection_set(client)
            self.client_table.focus(client)
        self.connection_detail()

    def connection_detail(self):
        client = self.client()
        diagnostic = self.client_diagnostics.get(client)
        detail = diagnostic.detail if diagnostic else self.tr("Vérification de la configuration…")
        self.diagnostics_label.configure(text=f"{CLIENTS[client]} · {self.tr(detail)}")
        self.workspace_label.configure(text=workspace_detail(client, self.connection_options,
                                                              self.session_diagnostics.get(client, {}),
                                                              self.connection_grants.get(client, 0), tr=self.tr))

    def refresh(self):
        try:
            options = self.store.settings()
            sessions = self.store.active_session_diagnostics()
            active = {client: sum(states.values()) for client, states in sessions.items()}
            visible = ", ".join(f"{CLIENTS[key]} ({count})" for key, count in active.items())
            state = "MCP en pause" if options["paused"] else "MCP actif" if visible else "MCP prêt à être lancé"
            self.status.set(f"{self.tr(state)} · {visible}" if visible else self.tr(state))
            for name, value in self.options.items():
                value.set(bool(options[name]))
            self.pause_button.configure(text=self.tr("Reprendre les opérations" if options["paused"] else "Arrêt d’urgence"),
                                        command=lambda pause=not options["paused"]: self.set_paused(pause))
            if self.selected_page == "dashboard":
                metrics = self.store.metrics()
                rate = f"{metrics['successes'] / metrics['closed']:.0%}" if metrics["closed"] else "—"
                self.metrics_text["tasks"].set(self.tr("{total} · {closed} clôturée(s)").format(
                    total=metrics["tasks"], closed=metrics["closed"]))
                self.metrics_text["success"].set(rate)
                self.metrics_text["calls"].set(f"{metrics['calls']} · {metrics['errors']}")
                self.metrics_text["saved"].set(str(metrics["saved"]))
                duration = metrics["average_task_seconds"]
                average = f"{duration:.2f} s" if duration is not None else "—"
                retries = metrics["retries"] if metrics["retries"] is not None else "—"
                detail = self.tr("Réponses servies par le cache : {hits} · Durée moyenne : {average} · Reprises déclarées : {retries}")
                self.detail.configure(text=detail.format(hits=metrics["hits"], average=average, retries=retries))
                rows = [(row["id"], (datetime.fromtimestamp(row["at"]).strftime("%H:%M:%S"), CLIENTS[row["client"]],
                                    row["tool"], "OK" if row["ok"] else self.tr("Erreur"), f"{row['ms']:.1f} ms", row["bytes"]))
                        for row in self.store.recent_calls()]
                self.replace_rows(self.activity, rows)
            elif self.selected_page == "connections":
                self.connection_options = options
                self.session_diagnostics = sessions
                self.connection_grants = self.store.grant_counts()
                state_labels = {"configured": self.tr("Configurée"), "legacy": self.tr("À reconnecter"), "not_configured": self.tr("Non détectée"), "file_only": self.tr("Fichier détecté"),
                                "conflict": self.tr("Entrée différente"), "other_install": self.tr("Autre installation"),
                                "disabled": self.tr("Désactivée"), "error": self.tr("Lecture impossible"), "unavailable": self.tr("CLI introuvable")}
                rows = []
                for name, label in CLIENTS.items():
                    diagnostic = self.client_diagnostics.get(name)
                    state = state_labels[diagnostic.state] if diagnostic else self.tr("Vérification…")
                    installation = "—" if name not in self.detected else self.tr("Détectée") if self.detected[name] else self.tr("Non détectée")
                    profile = self.tr("Activé") if options[f"enabled_{name}"] else self.tr("Suspendu")
                    rows.append((name, (label, installation, state, active.get(name, 0), profile)))
                self.replace_rows(self.client_table, rows)
                self.connection_detail()
            elif self.selected_page == "optimization":
                rows = [(index, (CLIENTS[row["client"]], row["occurrences"], f"{row['tool']} → {row['next_tool']}"))
                        for index, row in enumerate(self.store.suggestions())]
                self.replace_rows(self.workflows, rows)
                self.refresh_workflow()
            elif self.selected_page == "security":
                self.auto_workspace.set(self.store.auto_workspace_enabled(self.client()))
        except sqlite3.Error as exc:
            self.banner.set(self.tr("Base temporairement indisponible : {error}").format(error=exc))

    def refresh_grants(self):
        try:
            self.replace_rows(self.grant_table, [(row["id"], (row["id"], CLIENTS[row["client"]], row["path"]))
                                                 for row in self.store.grants()])
        except sqlite3.Error as exc:
            self.banner.set(self.tr("Lecture des permissions impossible : {error}").format(error=exc))

    def action(self, callback, text):
        try:
            callback()
            self.banner.set(text)
        except (BridgeError, OSError, RuntimeError, sqlite3.Error) as exc:
            messagebox.showerror("AgentBridge", self.tr(str(exc)), parent=self.root)
        self.refresh()

    def save_option(self, name):
        self.action(lambda: self.store.set_option(name, self.options[name].get()), self.tr("Réglages enregistrés."))

    def save_language(self, event):
        choice = event.widget
        french = bool(choice.current())
        try:
            self.store.set_ui_french(french)
        except sqlite3.Error as exc:
            choice.current(int(self.saved_french))
            messagebox.showerror("AgentBridge", self.tr("Base temporairement indisponible : {error}").format(error=exc),
                                 parent=self.root)
            return
        self.saved_french = french
        self.banner.set(translate("Quittez AgentBridge depuis l’icône de notification, puis relancez-le pour appliquer la langue.",
                                  french=french)
                        if french != self.french else "")

    def save_auto_workspace(self):
        client, enabled = self.client(), self.auto_workspace.get()
        self.action(lambda: self.store.set_auto_workspace_enabled(client, enabled),
                    self.tr("Suivi des dossiers de travail activé pour ce profil.") if enabled
                    else self.tr("Suivi des dossiers de travail désactivé pour ce profil."))

    def grant(self):
        path = filedialog.askdirectory(title=self.tr("Dossier local à autoriser"), parent=self.root, mustexist=True)
        if path and messagebox.askyesno(self.tr("Autoriser les métadonnées"),
                                       self.tr("Autoriser {client} à lister ce dossier et ses sous-dossiers ?\n\n{path}").format(
                                           client=self.profile.get(), path=path),
                                       parent=self.root):
            self.action(lambda: self.store.grant(self.client(), Path(path)), self.tr("Dossier autorisé."))
            self.refresh_grants()

    def revoke(self):
        selected = self.grant_table.selection()
        if selected:
            self.action(lambda: self.store.revoke(int(selected[0])), self.tr("Autorisation révoquée."))
            self.refresh_grants()

    def demo(self):
        if messagebox.askyesno(self.tr("Démonstration"),
                               self.tr("Créer cinq fichiers fictifs et autoriser {client} à en lire les métadonnées ?").format(
                                   client=self.profile.get()),
                               parent=self.root):
            self.action(lambda: self.store.grant(self.client(), demo_folder(self.store.path.parent / "demos")),
                        self.tr("Dossier de démonstration créé. Copiez le prompt de relevé depuis cet écran."))

    def set_paused(self, paused):
        self.action(lambda: self.store.set_option("paused", paused), self.tr("MCP en pause.") if paused else self.tr("Opérations reprises."))

    def toggle_profile(self):
        key = f"enabled_{self.client()}"
        self.action(lambda: self.store.set_option(key, not self.store.settings()[key]), self.tr("Profil mis à jour."))

    def erase(self):
        if messagebox.askyesno(self.tr("Effacer l’historique"), self.tr("Supprimer les appels, les tâches, les séquences apprises et les relevés de métadonnées ?"),
                               icon="warning", parent=self.root):
            self.action(self.store.erase_history, self.tr("Historique effacé."))

    def change_codex(self, connect):
        if self.pending:
            self.banner.set(self.tr("Une opération Codex est en cours."))
            return
        question = ("Ajouter l’entrée MCP agentbridge dans la configuration utilisateur de Codex ?" if connect
                    else "Retirer l’entrée MCP agentbridge dans la configuration utilisateur de Codex ?")
        if not messagebox.askyesno(self.tr("Configuration Codex"), self.tr(question), parent=self.root):
            return

        def change():
            (connect_codex if connect else disconnect_codex)(self.store.path)
            self.store.set_option("enabled_codex", connect)
            return self.inspect_clients()

        self.banner.set(self.tr("Mise à jour de la configuration Codex…"))
        self.pending = (self.executor.submit(change), self.tr("Configuration mise à jour. Ouvrez un nouveau chat Codex."))

    def diagnose(self):
        if not self.pending:
            self.pending = (self.executor.submit(self.inspect_clients), "")

    def inspect_clients(self):
        return detect_clients(), {name: client_config_status(name, self.store.path) for name in CLIENTS}

    def start_probe(self):
        if self.probe_job is None:
            client = self.client()
            self.probe_button.configure(state="disabled")
            self.probe_label.configure(text=f"{CLIENTS[client]} · {self.tr('Test du serveur local en cours…')}")
            self.probe_job = (self.executor.submit(probe_local, client), CLIENTS[client])

    def show_probe_result(self):
        future, name = self.probe_job
        self.probe_job = None
        self.probe_button.configure(state="normal")
        try:
            tools = future.result()
            message = self.tr("MCP local opérationnel · {tools} outils découverts.").format(tools=tools)
        except (RuntimeError, OSError) as exc:
            message = self.tr(str(exc))
        self.probe_label.configure(text=f"{name} · {message}")

    def run_benchmark(self):
        if self.benchmark_job is None:
            self.benchmark_button.configure(state="disabled")
            self.benchmark_export.configure(state="disabled")
            self.benchmark_report = None
            self.benchmark_result.configure(text=self.tr("Comparaison en cours sur des fichiers fictifs…"))
            self.benchmark_job = self.executor.submit(run_benchmark)

    def show_benchmark(self):
        future, self.benchmark_job = self.benchmark_job, None
        self.benchmark_button.configure(state="normal")
        try:
            report = future.result()
            baseline, optimized = report["baseline"], report["optimized"]
            validity = self.tr("Résultats identiques") if report["same_results"] else self.tr("Résultats divergents")
            self.benchmark_report = report
            self.benchmark_export.configure(state="normal")
            summary = self.tr("{validity} · {before_calls} → {after_calls} appels · "
                              "{before_bytes} → {after_bytes} octets · "
                              "{before_ms:.1f} → {after_ms:.1f} ms par tâche (médiane locale).")
            self.benchmark_result.configure(text=summary.format(
                validity=validity, before_calls=baseline["tool_calls"], after_calls=optimized["tool_calls"],
                before_bytes=baseline["tool_text_bytes"], after_bytes=optimized["tool_text_bytes"],
                before_ms=baseline["local_median_ms"], after_ms=optimized["local_median_ms"]))
        except (BridgeError, OSError, KeyError, sqlite3.Error) as exc:
            self.benchmark_result.configure(text=self.tr("Banc local interrompu : {error}").format(error=self.tr(str(exc))))

    def save_benchmark(self):
        if self.benchmark_report is not None:
            self.save_csv(self.tr("agentbridge-banc.csv"), export_benchmark, self.benchmark_report)

    def choose_snapshot(self):
        try:
            snapshots = list_snapshots(self.store)
        except sqlite3.Error as exc:
            self.banner.set(self.tr("Lecture des relevés impossible · {error}").format(error=exc))
            return
        if not snapshots:
            self.banner.set(self.tr("Aucun relevé à exporter. Demandez d’abord à l’agent de relever un dossier."))
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(self.tr("Exporter un relevé"))
        dialog.transient(self.root)
        panel = ttk.Frame(dialog, padding=16)
        panel.pack(fill="both", expand=True)
        labels = []
        for index, snapshot in enumerate(snapshots, 1):
            client = CLIENTS[snapshot["client"]]
            folder = snapshot["folder"]
            if not folder:
                path = snapshot["grant_path"]
                folder = self.tr("Autorisation {name}").format(name=Path(path).name) if path else self.tr("Dossier de session")
            stamp = datetime.fromtimestamp(snapshot["captured"]).strftime("%Y-%m-%d %H:%M:%S")
            labels.append(f"{index}. {client} · {stamp} · {folder}")
        ttk.Label(panel, text=self.tr("Relevé")).pack(anchor="w")
        selection = ttk.Combobox(panel, state="readonly", values=labels, width=66)
        selection.current(0)
        selection.pack(fill="x", pady=(2, 10))
        ttk.Label(panel, text=self.tr("Vue du relevé")).pack(anchor="w")
        view = ttk.Combobox(panel, state="readonly", values=(self.tr("Relevé complet"), self.tr("Différences")))
        view.current(0)
        view.pack(anchor="w", pady=(2, 10))

        def save():
            row = snapshots[selection.current()]
            mode = ("full", "changes")[view.current()]
            dialog.destroy()
            self.save_csv(self.tr("agentbridge-releve.csv"), export_snapshot, self.store, row["client"], row["tag"], mode)

        ttk.Button(panel, text=self.tr("Choisir le fichier CSV…"), style="Accent.TButton", command=save).pack(anchor="e")
        dialog.bind("<Escape>", lambda _event: dialog.destroy())
        dialog.wait_visibility()
        dialog.grab_set()
        selection.focus_set()

    def save_csv(self, filename, exporter, *data):
        if self.export_job is not None:
            self.banner.set(self.tr("Un export est en cours."))
            return
        path = filedialog.asksaveasfilename(parent=self.root, title=self.tr("Enregistrer le rapport CSV"),
                                            defaultextension=".csv", initialfile=filename,
                                            filetypes=[("CSV", "*.csv")])
        if path:
            self.banner.set(self.tr("Export CSV en cours…"))
            self.export_job = self.executor.submit(exporter, *data, Path(path))

    def show_export_result(self):
        future, self.export_job = self.export_job, None
        try:
            count = future.result()
            self.banner.set(self.tr("Export CSV terminé · {count} ligne(s) de données.").format(count=count))
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.banner.set(self.tr("Export CSV impossible · {error}").format(error=self.tr(str(exc))))

    def refresh_workflow(self):
        client = self.client()
        validated = self.store.workflow_validated(client)
        self.workflow_button.configure(text=self.tr("Désactiver ce workflow") if validated else self.tr("Tester et valider"),
                                       state="disabled" if self.workflow_job else "normal")
        message = (self.tr("Validé pour ce profil. L’outil run_workflow peut être appelé par le client.")
                   if validated else self.tr("Validation sur deux dossiers fictifs. Les mêmes permissions régissent son exécution."))
        if self.workflow_job:
            message = self.tr("Validation en cours pour {client}…").format(client=CLIENTS[self.workflow_job[1]])
        self.workflow_status.configure(text=message)

    def change_workflow(self):
        if self.workflow_job is not None:
            return
        client = self.client()
        if self.store.workflow_validated(client):
            self.action(lambda: self.store.set_workflow_validated(client, False), self.tr("Workflow désactivé pour ce profil."))
            return

        self.workflow_job = (self.executor.submit(self.store.set_workflow_validated, client, True), client)
        self.refresh_workflow()

    def show_workflow_result(self):
        (future, client), self.workflow_job = self.workflow_job, None
        try:
            future.result()
            self.banner.set(self.tr("Workflow v1 validé sur deux jeux de fichiers pour {client}.").format(client=CLIENTS[client]))
        except (BridgeError, OSError, RuntimeError, sqlite3.Error) as exc:
            self.banner.set(self.tr("Validation du workflow échouée · {error}").format(error=self.tr(str(exc))))
        self.refresh()

    def copy(self, value):
        self.root.clipboard_clear()
        self.root.clipboard_append(value)
        self.banner.set(self.tr("Copié dans le presse-papiers."))

    def show_config(self):
        client = self.client()
        paths = {"codex": self.tr("%USERPROFILE%\\.codex\\config.toml (ou le dossier CODEX_HOME configuré)"),
                 "claude": self.tr("Configuration utilisateur de Claude Desktop · claude_desktop_config.json"),
                 "cursor": self.tr("%USERPROFILE%\\.cursor\\mcp.json · Le diagnostic vérifie cette configuration utilisateur.")}
        dialog = tk.Toplevel(self.root)
        dialog.title(self.tr("Configuration {profile}").format(profile=self.profile.get()))
        dialog.configure(bg=BG)
        dialog.transient(self.root)
        dialog.geometry("720x350")
        ttk.Label(dialog, text=paths[client], padding=12, wraplength=680).pack(anchor="w")
        snippet = config_snippet(client, self.store.path)
        box = tk.Text(dialog, height=9, bg=SURFACE, fg=FG, insertbackground=FG, font=("Consolas", 10), wrap="word")
        box.pack(fill="both", expand=True, padx=12)
        box.insert("1.0", snippet)
        box.configure(state="disabled")
        ttk.Label(dialog, text=self.tr("Fusionnez cette entrée avec la configuration existante puis relancez le client."),
                  style="Muted.TLabel", padding=(12, 7)).pack(anchor="w")
        ttk.Button(dialog, text=self.tr("Copier la configuration"), command=lambda: self.copy(snippet)).pack(anchor="e", padx=12, pady=(0, 12))

    def setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw

            package = Path(__file__).parent
            icon = package / "AgentBridge.ico"
            if not icon.is_file():
                icon = package.parent / "packaging" / "AgentBridge.ico"
            if icon.is_file():
                self.root.iconbitmap(str(icon))
                with Image.open(icon) as opened:
                    image = opened.convert("RGBA")
            else:
                image = Image.new("RGBA", (64, 64), SURFACE)
                draw = ImageDraw.Draw(image)
                draw.rounded_rectangle((10, 10, 54, 54), radius=11, outline=ACCENT, width=5)
                draw.line((19, 42, 32, 21, 45, 42), fill=ACCENT, width=5)
            self.tray = pystray.Icon("AgentBridge", image, "AgentBridge", pystray.Menu(
                pystray.MenuItem(self.tr("Ouvrir AgentBridge"), lambda: self.events.put("show"), default=True),
                pystray.MenuItem(self.tr("Arrêt d’urgence"), lambda: self.events.put("pause")),
                pystray.MenuItem(self.tr("Quitter l’interface"), lambda: self.events.put("quit")),
            ))

            def ready(icon):
                icon.visible = True
                self.events.put("ready")

            self.tray.run_detached(setup=ready)
        except (ImportError, OSError, RuntimeError, tk.TclError) as exc:
            self.banner.set(self.tr("Zone de notification indisponible : {error}").format(error=exc))

    def hide(self):
        if self.tray_ready:
            self.root.withdraw()
        else:
            self.quit()

    def quit(self):
        if self.tray is not None:
            self.tray.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()

    def poll(self, ticks=0):
        if self.benchmark_job and self.benchmark_job.done():
            self.show_benchmark()
        if self.export_job and self.export_job.done():
            self.show_export_result()
        if self.workflow_job and self.workflow_job[0].done():
            self.show_workflow_result()
        if self.probe_job and self.probe_job[0].done():
            self.show_probe_result()
        if self.pending and self.pending[0].done():
            future, message = self.pending
            self.pending = None
            try:
                self.detected, self.client_diagnostics = future.result()
                if message:
                    self.banner.set(message)
            except (RuntimeError, OSError, sqlite3.Error) as exc:
                self.banner.set(self.tr(str(exc)))
            self.refresh()
        while True:
            try:
                event = self.events.get_nowait()
            except Empty:
                break
            if event == "ready":
                self.tray_ready = True
            elif event == "show":
                self.root.deiconify()
                self.root.lift()
            elif event == "pause":
                self.set_paused(True)
            elif event == "quit":
                self.quit()
                return
        if ticks % 8 == 0:
            self.refresh()
        self.root.after(250, self.poll, ticks + 1)


def run(store: Store) -> None:
    root = tk.Tk()
    App(root, store)
    root.mainloop()
