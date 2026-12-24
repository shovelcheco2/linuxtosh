from dataclasses import dataclass
from functools import partial

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")

from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402

from linuxtosh.core.engine import ApplyError, Engine, Step, describe, fingerprint
from linuxtosh.core.registry import RegistryError
from linuxtosh.core.targets import File, ShellExtension, Target, TargetError
from linuxtosh.modules import MODULES, NOTICES, RADII, window_radius, windows

APP_ID = "io.github.shovelcheco2.Linuxtosh"
ERRORS = (ApplyError, RegistryError, TargetError)

TITLES = {
    "janelas": ("Janelas", "Cores, cantos e botões coloridos nos apps GTK 4"),
    "barra": ("Barra superior", "Translúcida, com menu do sistema e relógio à direita"),
    "botoes": ("Botões à esquerda", "Fechar, minimizar e maximizar no lado esquerdo"),
    "fonte": ("Fonte Inter", "Na interface, nos documentos e nos títulos"),
    "dock": ("Dock", "Embaixo, centralizado e com a lixeira"),
}
RADIUS_NAMES = {20: "Golden Gate (20 px)", 26: "Tahoe (26 px)", 10: "Clássico (10 px)"}

LABELS = {
    "button-layout": "Posição dos botões",
    "font-name": "Fonte da interface",
    "document-font-name": "Fonte dos documentos",
    "titlebar-font": "Fonte dos títulos",
    "dock-position": "Posição do dock",
    "extend-height": "Dock de ponta a ponta",
    "show-apps-at-top": "Botão de aplicativos no início",
    "show-trash": "Lixeira no dock",
    "running-indicator-style": "Indicador de app aberto",
    "custom-theme-shrink": "Dock compacto",
}


def label(target: Target) -> str:
    if isinstance(target, File):
        return target.path.replace(GLib.get_home_dir(), "~", 1)
    if isinstance(target, ShellExtension):
        return "Extensão da barra"
    return LABELS.get(target.key, str(target))


@dataclass
class Change:
    module: str
    enable: bool
    steps: list[Step]


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, engine: Engine) -> None:
        super().__init__(application=app, title="Linuxtosh", default_width=520, default_height=600)
        self.engine = engine
        self.applied: set[str] = set()
        self.loading = False

        self.switches: dict[str, Adw.SwitchRow] = {}
        looks = Adw.PreferencesGroup(title="Aparência", description="Nada muda antes de você revisar e confirmar.")
        for module, (title, subtitle) in TITLES.items():
            row = Adw.SwitchRow(title=title, subtitle=subtitle)
            row.connect("notify::active", self._on_changed)
            self.switches[module] = row
            looks.add(row)
            if module == "janelas":
                self.radius = Adw.ComboRow(title="Canto das janelas",
                                           model=Gtk.StringList.new([RADIUS_NAMES[radius] for radius in RADII]))
                self.radius.connect("notify::selected", self._on_changed)
                row.bind_property("active", self.radius, "sensitive", GObject.BindingFlags.SYNC_CREATE)
                looks.add(self.radius)

        self.undo = Adw.ButtonRow(title="Restaurar tudo ao original")
        self.undo.add_css_class("destructive-action")
        self.undo.connect("activated", self._on_restore_all)
        original = Adw.PreferencesGroup()
        original.add(self.undo)

        page = Adw.PreferencesPage()
        page.add(looks)
        page.add(original)

        self.review = Gtk.Button(label="Revisar", tooltip_text="Ver o que vai mudar")
        self.review.add_css_class("suggested-action")
        self.review.connect("clicked", self._on_review)
        header = Adw.HeaderBar()
        header.pack_end(self.review)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        self.toasts = Adw.ToastOverlay(child=view)
        self.set_content(self.toasts)
        self.reload()

    def reload(self) -> None:
        self.loading = True
        try:
            entries = self.engine.registry.load()
            # Um item que o usuário mudou e quis manter não deixa o módulo ligado.
            self.applied = {entry.module for target, entry in entries.items()
                            if fingerprint(target.read()) in entry.written}
            self.undo.set_sensitive(bool(entries))
            self.radius.set_selected(RADII.index(window_radius()))
        except ERRORS as error:
            self._alert("Não foi possível ler o estado", str(error))
        for module, row in self.switches.items():
            row.set_active(module in self.applied)
        self.loading = False
        self._on_changed()

    def _source(self, module: str):
        if module == "janelas":
            return partial(windows, RADII[self.radius.get_selected()])
        return MODULES[module]

    def pending(self) -> list[Change]:
        changes = []
        for module, row in self.switches.items():
            if row.get_active():
                steps = self.engine.preview(module, self._source(module)())
                # Num módulo já aplicado, o que o usuário mudou por fora não conta como pendência.
                if module not in self.applied or any(not step.changed_by_user for step in steps):
                    changes.append(Change(module, True, steps))
            elif module in self.applied:
                changes.append(Change(module, False, self._undo_steps(module)))
        return changes

    def _undo_steps(self, module: str) -> list[Step]:
        steps = []
        for target, entry in self.engine.registry.load().items():
            current = target.read()
            if entry.module == module and current != entry.before:
                steps.append(Step(target, current, entry.before, fingerprint(current) not in entry.written))
        return steps

    def _on_changed(self, *_args) -> None:
        if self.loading:
            return
        try:
            self.review.set_sensitive(bool(self.pending()))
        except ERRORS:
            # A revisão mostra o motivo.
            self.review.set_sensitive(True)

    def _on_review(self, _button: Gtk.Button) -> None:
        try:
            changes = self.pending()
        except ERRORS as error:
            self._alert("Não foi possível preparar as mudanças", str(error))
            return
        page = Adw.PreferencesPage()
        for change in changes:
            title = TITLES[change.module][0]
            group = Adw.PreferencesGroup(title=title if change.enable else f"{title}: voltar ao original")
            if change.enable and change.steps and change.module in NOTICES:
                group.set_description(NOTICES[change.module])
            for step in change.steps:
                text = f"{describe(step.target, step.current)} → {describe(step.target, step.desired)}"
                if step.changed_by_user:
                    text += "\nMudado por você depois do Linuxtosh"
                group.add(Adw.ActionRow(title=label(step.target), subtitle=text, use_markup=False))
            if not change.steps:
                group.add(Adw.ActionRow(title="Já está assim, nada a mudar"))
            page.add(group)

        dialog = Adw.Dialog(title="Revisar mudanças", content_width=480, content_height=520)
        cancel = Gtk.Button(label="Cancelar")
        cancel.connect("clicked", lambda _button: dialog.close())
        confirm = Gtk.Button(label="Aplicar")
        confirm.add_css_class("suggested-action")
        confirm.connect("clicked", self._on_confirm, dialog, changes)
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        header.pack_start(cancel)
        header.pack_end(confirm)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        dialog.set_child(view)
        dialog.present(self)

    def _on_confirm(self, _button: Gtk.Button, dialog: Adw.Dialog, changes: list[Change]) -> None:
        dialog.close()
        problems: list[str] = []
        kept: dict[str, str] = {}
        for change in changes:
            try:
                if change.enable:
                    self.engine.apply(change.module, self._source(change.module)())
                else:
                    kept |= self._restore(change.module, problems)
            except ERRORS as error:
                problems.append(f"{TITLES[change.module][0]}: {error}")
        self._finish("Mudanças aplicadas", problems, kept)

    def _restore(self, module: str | None, problems: list[str], force: bool = False) -> dict[str, str]:
        """Devolve os itens mantidos e o módulo de cada um."""
        entries = self.engine.registry.load()
        report = self.engine.restore(module, lambda _target: force)
        problems += [message for _, message in report.failed]
        return {label(target): entries[target].module for target in report.kept}

    def _on_restore_all(self, _row: Adw.ButtonRow) -> None:
        dialog = Adw.AlertDialog(heading="Restaurar tudo?",
                                 body="Tudo o que o Linuxtosh aplicou volta a ser como era antes.")
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("restore", "Restaurar")
        dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response::restore", lambda *_args: self._restore_all())
        dialog.present(self)

    def _restore_all(self) -> None:
        problems: list[str] = []
        kept: dict[str, str] = {}
        try:
            kept = self._restore(None, problems)
        except ERRORS as error:
            problems.append(str(error))
        self._finish("Tudo voltou ao original", problems, kept)

    def _finish(self, success: str, problems: list[str], kept: dict[str, str]) -> None:
        self.reload()
        if problems:
            self._alert("Parte das mudanças falhou", "\n\n".join(problems))
        elif kept:
            self._ask_about_kept(kept)
        else:
            self.toasts.add_toast(Adw.Toast(title=success))

    def _ask_about_kept(self, kept: dict[str, str]) -> None:
        modules = set(kept.values())
        dialog = Adw.AlertDialog(heading="Alguns itens foram mantidos",
                                 body="Você mudou estes itens depois do Linuxtosh:\n\n" + "\n".join(kept))
        dialog.add_response("keep", "Manter")
        dialog.add_response("force", "Voltar ao original")
        dialog.set_response_appearance("force", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response::force", lambda *_args: self._force(modules))
        dialog.present(self)

    def _force(self, modules: set[str]) -> None:
        problems: list[str] = []
        try:
            for module in modules:
                self._restore(module, problems, force=True)
        except ERRORS as error:
            problems.append(str(error))
        self._finish("Itens restaurados", problems, {})

    def _alert(self, heading: str, body: str) -> None:
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("ok", "Fechar")
        dialog.present(self)


class App(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        GLib.set_application_name("Linuxtosh")

    def do_activate(self) -> None:
        window = self.get_active_window() or Window(self, Engine())
        window.present()


def run() -> int:
    return App().run([])
