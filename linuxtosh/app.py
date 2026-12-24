import os
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")

from gi.repository import Adw, Gdk, Gio, GLib, GObject, Gtk  # noqa: E402

from linuxtosh.core.engine import ApplyError, Engine, Step, describe, fingerprint
from linuxtosh.core.registry import RegistryError
from linuxtosh.core.targets import (CommentedJsonKey, CursorTheme, File, IconTheme, JsonKey, JsonListItem,
                                    ShellExtension, Target, TargetError)
from linuxtosh.modules import (ACCENTS, DOCK_SIZES, FOLDERS, GLASS, ICON_STYLES, LOCK_EXTENSION, MAGNIFY, MODULES, NOTICES,
                               PRESET, PRESETS, RADII, SPEEDS, accent, accent_choice, available, bar, dock, dock_size,
                               firefox, folder_choice, gecko_profiles, glass_choice, icons, magnify_choice, restore,
                               restored_modules, speed_choice, style_choice, window_radius, windows)
from linuxtosh.suggestions import Suggestions, read_machine, suggest

APP_ID = "io.github.shovelcheco2.Linuxtosh"
ERRORS = (ApplyError, RegistryError, TargetError)

TITLES = {
    "janelas": ("Janelas", "Cores, cantos e botões coloridos nos apps GTK"),
    "botoes": ("Botões à esquerda", "Fechar, minimizar e maximizar no lado esquerdo"),
    "firefox": (", ".join(dict.fromkeys(gecko_profiles().values())) or "Firefox",
                "Botões, cantos e cores iguais aos das janelas"),
    "navegadores": ("Brave, Chrome e Edge", "Botões de janela do macOS, também nos apps web"),
    "editores": ("VS Code e Obsidian", "Botões de janela do macOS"),
    "cor": ("Cor de destaque", "Nos botões, seleções e controles"),
    "icones": ("Ícones", "Apps e pastas no estilo do macOS, do projeto MacTahoe"),
    "seta": ("Seta do mouse", "Preta com borda branca, como a do macOS"),
    "fonte": ("Fonte Inter", "Na interface, nos documentos e nos títulos"),
    "barra": ("Barra superior", "Com menu do sistema e relógio à direita"),
    "dock": ("Dock", "Embaixo, centralizado e com a lixeira"),
    "bloqueio": ("Tela de bloqueio", "Relógio no alto e senha embaixo, como no macOS"),
}
# Cada grupo vai do módulo indicado até o próximo desta lista, na ordem de TITLES.
GROUPS = {"janelas": "Janelas e apps", "cor": "Cores, ícones e fonte", "barra": "Barra, dock e bloqueio"}
# Mexe na tela da senha: só liga por escolha direta, não junto com um estilo pronto.
OPTIONAL = "bloqueio"
WITH_OPTIONS = {"janelas", "cor", "icones", "barra", "dock"}
CUSTOM = "Personalizado"
# Proporções dos Ajustes do Sistema do macOS.
CSS = """
headerbar button.text-button { min-height: 18px; padding: 5px 12px; }
preferencesgroup > box > box.header { margin-left: 14px; margin-right: 14px; }
row box.header { min-height: 40px; }
row switch { padding: 2px; }
row switch > slider { min-width: 18px; min-height: 14px; }
row.combo image.dropdown-arrow {
  padding: 2px;
  border-radius: 100%;
  background-color: color-mix(in srgb, currentColor 10%, transparent);
}
row.expander list.nested > row { background-color: color-mix(in srgb, currentColor 3%, transparent); }
row.expander list.nested box.header { margin-left: 28px; }
"""
RADIUS_NAMES = {16: "Golden Gate (16 px)", 26: "Tahoe (26 px)", 10: "Clássico (10 px)"}
MAGNIFY_NAMES = {"desligado": "Desligado", "minimo": "Bem pequeno", "leve": "Leve", "medio": "Médio", "grande": "Grande"}
STYLE_NAMES = {"padrao": "Padrão", "tingido": "Tingido"}
SPEED_NAMES = {"lenta": "Lenta", "normal": "Normal", "rapida": "Rápida"}
GLASS_NAMES = {"solido": "Sólido", "quase": "Quase sólido", "translucido": "Translúcido"}

LABELS = {
    "accent-color": "Cor de destaque",
    "gtk-theme": "Tema dos apps GTK 3",
    "icon-theme": "Tema de ícones",
    "cursor-theme": "Seta do mouse",
    "button-layout": "Posição dos botões",
    "font-name": "Fonte da interface",
    "document-font-name": "Fonte dos documentos",
    "titlebar-font": "Fonte dos títulos",
    "font-antialiasing": "Suavização das letras",
    "dock-position": "Posição do dock",
    "extend-height": "Dock de ponta a ponta",
    "show-apps-at-top": "Botão de aplicativos no início",
    "show-trash": "Lixeira no dock",
    "running-indicator-style": "Indicador de app aberto",
    "custom-theme-shrink": "Dock compacto",
    "dash-max-icon-size": "Tamanho dos ícones do dock",
    "transparency-mode": "Tipo de transparência do dock",
    "background-opacity": "Opacidade do dock",
    "click-action": "Clique no ícone do dock",
}


def label(target: Target) -> str:
    if isinstance(target, File):
        return target.path.replace(GLib.get_home_dir(), "~", 1)
    if isinstance(target, ShellExtension):
        return "Extensão da tela de bloqueio" if target.uuid == LOCK_EXTENSION else "Extensão da barra"
    if isinstance(target, CursorTheme):
        return "Cursores MacTahoe"
    if isinstance(target, IconTheme):
        return "Ícones MacTahoe"
    if isinstance(target, JsonListItem):
        return f"{target.path} {target.item}".replace(GLib.get_home_dir(), "~", 1)
    if isinstance(target, CommentedJsonKey) or isinstance(target, JsonKey) and target.keys == ("frame",):
        return str(target).replace(GLib.get_home_dir(), "~", 1)
    if isinstance(target, JsonKey):
        profile = os.path.basename(os.path.dirname(target.path))
        return f"Tema do {target.program}" + ("" if profile == "Default" else f" ({profile})")
    return LABELS.get(target.key, str(target))


@dataclass
class Change:
    module: str
    enable: bool
    steps: list[Step]


def change_text(step: Step) -> str:
    if isinstance(step.target, File) and not any(isinstance(state, dict) and "link" in state
                                                 for state in (step.current, step.desired)):
        if step.current is None:
            return "Arquivo novo"
        return "Arquivo removido" if step.desired is None else "Conteúdo atualizado"
    return f"{describe(step.target, step.current)} → {describe(step.target, step.desired)}"


def seen_mark() -> str:
    return os.path.join(GLib.get_user_state_dir(), "linuxtosh", "sugestoes-vistas")


class ModuleRow(Adw.ExpanderRow):
    # O interruptor do próprio ExpanderRow abre a linha ao ligar, e um estilo pronto abriria todas.
    active = GObject.Property(type=bool, default=False)

    def __init__(self, title: str, subtitle: str) -> None:
        super().__init__(title=title, subtitle=subtitle)
        switch = Gtk.Switch(valign=Gtk.Align.CENTER)
        switch.update_property([Gtk.AccessibleProperty.LABEL], [title])
        self.bind_property("active", switch, "active", GObject.BindingFlags.BIDIRECTIONAL)
        self.add_suffix(switch)
        # A seta do ExpanderRow fica na ponta e tiraria o interruptor da coluna das linhas simples.
        suffixes = switch.get_parent()
        header = suffixes.get_parent()
        header.reorder_child_after(suffixes, header.get_last_child())

    def get_active(self) -> bool:
        return self.active

    def set_active(self, active: bool) -> None:
        self.active = active


class Window(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, engine: Engine) -> None:
        super().__init__(application=app, title="Linuxtosh", default_width=520, default_height=600)
        self.engine = engine
        self.applied: set[str] = set()
        self.loading = False

        self.switches: dict[str, Adw.SwitchRow | ModuleRow] = {}
        self.preset = Adw.ComboRow(title="Estilo pronto", subtitle="Liga tudo, menos a tela de bloqueio",
                                   model=Gtk.StringList.new([CUSTOM, *PRESETS]))
        self.preset.connect("notify::selected", self._on_preset)
        ready = Adw.PreferencesGroup(description="Nada muda antes de você revisar e confirmar.")
        ready.add(self.preset)
        ideas = Adw.ActionRow(title="Sugestões para este computador", activatable=True)
        ideas.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        ideas.connect("activated", lambda _row: self.show_suggestions())
        ready.add(ideas)
        self.again = Adw.ActionRow(title="Reaplicar minhas escolhas", activatable=True,
                                   subtitle="Volta ao que estava antes de restaurar")
        self.again.add_suffix(Gtk.Image(icon_name="go-next-symbolic"))
        self.again.connect("activated", self._on_again)
        ready.add(self.again)
        self.page = Adw.PreferencesPage()
        self.page.add(ready)
        for module, (title, subtitle) in TITLES.items():
            if module in GROUPS:
                group = Adw.PreferencesGroup(title=GROUPS[module])
                self.page.add(group)
            kind = ModuleRow if module in WITH_OPTIONS else Adw.SwitchRow
            row = kind(title=title, subtitle=subtitle)
            row.connect("notify::active", self._on_switch, module)
            self.switches[module] = row
            group.add(row)
            if module == "janelas":
                self.radius = self._choice(row, "Canto das janelas", [RADIUS_NAMES[radius] for radius in RADII])
            elif module == "cor":
                self.accent = self._choice(row, "Cor", [name.capitalize() for name in ACCENTS])
            elif module == "icones":
                self.folders = self._choice(row, "Cor das pastas", [name.capitalize() for name in FOLDERS])
                self.style = self._choice(row, "Estilo dos ícones", [STYLE_NAMES[name] for name in ICON_STYLES])
                self.style.set_subtitle("No dock e na tela de aplicativos")
            elif module == "barra":
                self.glass = self._choice(row, "Vidro", [GLASS_NAMES[name] for name in GLASS])
                self.glass.set_subtitle("Na barra, nos menus e no dock")
            elif module == "dock":
                self.size = Adw.SpinRow.new_with_range(DOCK_SIZES[0], DOCK_SIZES[-1], 2)
                self.size.set_title("Tamanho dos ícones")
                self.size.set_subtitle("Em pixels")
                self.size.connect("notify::value", self._on_changed)
                row.bind_property("active", self.size, "sensitive", GObject.BindingFlags.SYNC_CREATE)
                row.add_row(self.size)
                self.magnify = self._choice(row, "Aumento", [MAGNIFY_NAMES[name] for name in MAGNIFY])
                self.speed = self._choice(row, "Velocidade", [SPEED_NAMES[name] for name in SPEEDS])

        self.undo = Adw.ButtonRow(title="Restaurar tudo ao original")
        self.undo.add_css_class("destructive-action")
        self.undo.connect("activated", self._on_restore_all)
        original = Adw.PreferencesGroup()
        original.add(self.undo)

        self.page.add(original)

        self.review = Gtk.Button(label="Revisar", valign=Gtk.Align.CENTER)
        self.review.connect("clicked", self._on_review)
        header = Adw.HeaderBar()
        header.pack_end(self.review)
        view = Adw.ToolbarView(content=self.page)
        view.add_top_bar(header)
        self.toasts = Adw.ToastOverlay(child=view)
        self.set_content(self.toasts)
        self.reload()

    def _choice(self, module: ModuleRow, title: str, names: list[str]) -> Adw.ComboRow:
        row = Adw.ComboRow(title=title, model=Gtk.StringList.new(names))
        row.connect("notify::selected", self._on_changed)
        module.bind_property("active", row, "sensitive", GObject.BindingFlags.SYNC_CREATE)
        module.add_row(row)
        return row

    def reload(self) -> None:
        self.loading = True
        try:
            entries = self.engine.registry.load()
            # Um item que o usuário mudou e quis manter não deixa o módulo ligado.
            self.applied = {entry.module for target, entry in entries.items()
                            if fingerprint(target.read()) in entry.written}
            self.undo.set_sensitive(bool(entries))
            self.again.set_visible(bool(restored_modules(self.engine)))
            self.radius.set_selected(RADII.index(window_radius()))
            self.accent.set_selected(list(ACCENTS).index(accent_choice(self.applied)))
            self.folders.set_selected(list(FOLDERS).index(folder_choice()))
            self.style.set_selected(ICON_STYLES.index(style_choice()))
            self.size.set_value(dock_size(self.applied))
            self.magnify.set_selected(list(MAGNIFY).index(magnify_choice()))
            self.speed.set_selected(list(SPEEDS).index(speed_choice()))
            self.glass.set_selected(list(GLASS).index(glass_choice()))
        except ERRORS as error:
            self._alert("Não foi possível ler o estado", str(error))
        for module, row in self.switches.items():
            row.set_active(module in self.applied)
            row.set_visible(module in self.applied or available(module))
        self.loading = False
        self._on_changed()

    def _source(self, module: str):
        # O nível é guardado pela barra: sem ela, o dock volta ao padrão na mesma revisão.
        glass = list(GLASS)[self.glass.get_selected()] if self.switches["barra"].get_active() else "quase"
        if module == "janelas":
            return partial(windows, RADII[self.radius.get_selected()])
        if module == "firefox":
            return partial(firefox, RADII[self.radius.get_selected()])
        if module == "cor":
            return partial(accent, list(ACCENTS)[self.accent.get_selected()])
        if module == "icones":
            return partial(icons, list(FOLDERS)[self.folders.get_selected()], ICON_STYLES[self.style.get_selected()])
        if module == "dock":
            return partial(dock, list(MAGNIFY)[self.magnify.get_selected()], int(self.size.get_value()),
                           list(SPEEDS)[self.speed.get_selected()], glass)
        if module == "barra":
            return partial(bar, glass)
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

    def _look(self) -> tuple:
        return (RADII[self.radius.get_selected()], list(ACCENTS)[self.accent.get_selected()],
                list(FOLDERS)[self.folders.get_selected()], ICON_STYLES[self.style.get_selected()])

    def _show_preset(self) -> None:
        complete = all(row.get_active() for module, row in self.switches.items()
                       if row.get_visible() and module != OPTIONAL)
        looks = [(radius, *PRESET.values()) for radius in PRESETS.values()]
        self.loading = True
        self.preset.set_selected(looks.index(self._look()) + 1 if complete and self._look() in looks else 0)
        self.loading = False

    def _on_preset(self, *_args) -> None:
        if self.loading:
            return
        if self.preset.get_selected():
            self._fill(self.preset.get_selected_item().get_string())
        self._on_changed()

    def _fill(self, preset: str) -> None:
        # O vidro, o tamanho e a animação do dock são gosto de cada um: o estilo não mexe neles.
        self.loading = True
        for module, row in self.switches.items():
            if module != OPTIONAL:
                row.set_active(row.get_visible())
        self.radius.set_selected(RADII.index(PRESETS[preset]))
        self.accent.set_selected(list(ACCENTS).index(PRESET["destaque"]))
        self.folders.set_selected(list(FOLDERS).index(PRESET["pastas"]))
        self.style.set_selected(ICON_STYLES.index(PRESET["estilo"]))
        self.loading = False

    def _screen_height(self) -> int | None:
        heights = [monitor.get_geometry().height for monitor in self.get_display().get_monitors()]
        return min(heights, default=None)

    def first_time(self) -> bool:
        try:
            return not os.path.exists(seen_mark()) and not self.engine.registry.load()
        except ERRORS:
            return False

    def show_suggestions(self) -> None:
        ideas = suggest(read_machine(self._screen_height(), available("firefox"),
                                     browsers=available("navegadores")))
        group = Adw.PreferencesGroup(description="Escolhidas pela tela, memória, placa de vídeo e bateria. "
                                                 "Nada muda antes de você revisar e confirmar.")
        for title, reason in ideas.reasons:
            group.add(Adw.ActionRow(title=title, subtitle=reason))
        page = Adw.PreferencesPage()
        page.add(group)

        dialog = Adw.Dialog(title="Sugestões", content_width=460)
        skip = Gtk.Button(label="Pular", valign=Gtk.Align.CENTER)
        skip.connect("clicked", lambda _button: dialog.close())
        use = Gtk.Button(label="Usar sugestões", valign=Gtk.Align.CENTER)
        use.add_css_class("suggested-action")
        use.connect("clicked", lambda _button: self._use(ideas, dialog))
        dialog.connect("closed", lambda _dialog: self._mark_seen())
        header = Adw.HeaderBar(show_start_title_buttons=False, show_end_title_buttons=False)
        header.pack_start(skip)
        header.pack_end(use)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(header)
        dialog.set_child(view)
        dialog.present(self)

    def _mark_seen(self) -> None:
        try:
            os.makedirs(os.path.dirname(seen_mark()), exist_ok=True)
            with open(seen_mark(), "w", encoding="utf-8"):
                pass
        except OSError as error:
            print(error, file=sys.stderr)

    def _use(self, ideas: Suggestions, dialog: Adw.Dialog) -> None:
        dialog.close()
        self._fill(ideas.preset)
        self.loading = True
        if ideas.glass:
            self.glass.set_selected(list(GLASS).index(ideas.glass))
        if ideas.magnify:
            self.magnify.set_selected(list(MAGNIFY).index(ideas.magnify))
        if ideas.dock_size:
            self.size.set_value(ideas.dock_size)
        self.loading = False
        self._on_changed()
        if self.review.get_sensitive():
            self._on_review(self.review)
        else:
            self.toasts.add_toast(Adw.Toast(title="Tudo já está como sugerido"))

    def _on_again(self, _row: Adw.ActionRow) -> None:
        # Descarta o que foi mexido na janela e ainda não foi aplicado.
        self.reload()
        self.loading = True
        for module in restored_modules(self.engine):
            self.switches[module].set_active(True)
        self.loading = False
        self._on_changed()
        self._on_review(self.review)

    def _on_switch(self, row: Adw.SwitchRow | ModuleRow, _property: GObject.ParamSpec, module: str) -> None:
        # Os botões dos navegadores são desenhados pelo tema das janelas.
        if not self.loading and module == "navegadores" and row.get_active():
            self.switches["janelas"].set_active(True)
        elif not self.loading and module == "janelas" and not row.get_active():
            self.switches["navegadores"].set_active(False)
        self._on_changed()

    def _on_changed(self, *_args) -> None:
        if self.loading:
            return
        self._show_preset()
        try:
            self._allow_review(bool(self.pending()))
        except ERRORS:
            # A revisão mostra o motivo.
            self._allow_review(True)

    def _allow_review(self, allowed: bool) -> None:
        self.review.set_sensitive(allowed)
        self.review.set_tooltip_text("Ver o que vai mudar" if allowed else "Nenhuma mudança para revisar")
        # Azul só quando há o que revisar: apagado, o azul fica pesado e o texto perde contraste.
        if allowed:
            self.review.add_css_class("suggested-action")
        else:
            self.review.remove_css_class("suggested-action")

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
                text = change_text(step)
                if step.changed_by_user:
                    text += "\nMudado por você depois do Linuxtosh"
                group.add(Adw.ActionRow(title=label(step.target), subtitle=text, use_markup=False))
            if not change.steps:
                group.add(Adw.ActionRow(title="Já está assim, nada a mudar"))
            page.add(group)

        dialog = Adw.Dialog(title="Revisar mudanças", content_width=480, content_height=520)
        cancel = Gtk.Button(label="Cancelar", valign=Gtk.Align.CENTER)
        cancel.connect("clicked", lambda _button: dialog.close())
        confirm = Gtk.Button(label="Aplicar", valign=Gtk.Align.CENTER)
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
        # Lido aqui porque os controles só podem ser consultados na thread da interface.
        sources = {change.module: self._source(change.module) for change in changes}

        def work(problems: list[str], kept: dict[str, str]) -> None:
            for change in changes:
                try:
                    if change.enable:
                        self.engine.apply(change.module, sources[change.module]())
                    else:
                        kept |= self._restore(change.module, problems)
                except ERRORS as error:
                    problems.append(f"{TITLES[change.module][0]}: {error}")

        self._run("Aplicando…", "Mudanças aplicadas", work)

    def _run(self, message: str, success: str, work: Callable[[list[str], dict[str, str]], None]) -> None:
        """Os ícones são baixados e levam segundos; em outra thread a janela continua respondendo."""
        problems: list[str] = []
        kept: dict[str, str] = {}
        toast = Adw.Toast(title=message, timeout=0)
        self.toasts.add_toast(toast)
        self.page.set_sensitive(False)
        self._allow_review(False)

        def finish() -> bool:
            toast.dismiss()
            self.page.set_sensitive(True)
            self._finish(success, problems, kept)
            return GLib.SOURCE_REMOVE

        def run() -> None:
            try:
                work(problems, kept)
            except Exception as error:
                problems.append(str(error))
            finally:
                GLib.idle_add(finish)

        threading.Thread(target=run).start()

    def _restore(self, module: str | None, problems: list[str], force: bool = False) -> dict[str, str]:
        """Devolve os itens mantidos e o módulo de cada um."""
        entries = self.engine.registry.load()
        report = restore(self.engine, module, lambda _target: force)
        problems += [message for _, message in report.failed]
        return {label(target): entries[target].module for target in report.kept}

    def _on_restore_all(self, _row: Adw.ButtonRow) -> None:
        dialog = Adw.AlertDialog(heading="Restaurar tudo?",
                                 body="Tudo o que o Linuxtosh aplicou volta a ser como era antes. "
                                      "Suas escolhas ficam guardadas para reaplicar depois.")
        dialog.add_response("cancel", "Cancelar")
        dialog.add_response("restore", "Restaurar")
        dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.connect("response::restore", lambda *_args: self._restore_all())
        dialog.present(self)

    def _restore_all(self) -> None:
        self._run("Restaurando…", "Tudo voltou ao original",
                  lambda problems, kept: kept.update(self._restore(None, problems)))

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
        def work(problems: list[str], _kept: dict[str, str]) -> None:
            for module in modules:
                self._restore(module, problems, force=True)

        self._run("Restaurando…", "Itens restaurados", work)

    def _alert(self, heading: str, body: str) -> None:
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("ok", "Fechar")
        dialog.present(self)


class App(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        GLib.set_application_name("Linuxtosh")

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        provider = Gtk.CssProvider()
        provider.load_from_string(CSS)
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self) -> None:
        opened = self.get_active_window()
        window = opened or Window(self, Engine())
        window.present()
        if not opened and window.first_time():
            window.show_suggestions()


def run() -> int:
    return App().run([])
