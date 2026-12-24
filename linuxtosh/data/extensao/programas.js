import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {ensureActorVisibleInScrollView} from 'resource:///org/gnome/shell/misc/animationUtils.js';
import * as ParentalControlsManager from 'resource:///org/gnome/shell/misc/parentalControlsManager.js';
import * as AppFavorites from 'resource:///org/gnome/shell/ui/appFavorites.js';
import {AppMenu} from 'resource:///org/gnome/shell/ui/appMenu.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Overview} from 'resource:///org/gnome/shell/ui/overview.js';
import {ControlsManager, ControlsState} from 'resource:///org/gnome/shell/ui/overviewControls.js';
import {PopupMenuManager} from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';

import {DOCK} from './aumento.js';
import {syncStyle} from './central.js';

const COLUMNS = 7;
const ICON_SIZE = 64;
const DURATION = 150;
const ALL = 'Todos';
const CATEGORIES = [
    ['Utilitários', ['Utility']],
    ['Internet', ['Network']],
    ['Escritório', ['Office']],
    ['Imagem', ['Graphics']],
    ['Mídia', ['AudioVideo', 'Audio', 'Video']],
    ['Jogos', ['Game']],
    ['Educação', ['Education', 'Science']],
    ['Programação', ['Development']],
    ['Sistema', ['System', 'Settings']],
];

function fold(text) {
    return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
}

function groupsOf(info) {
    const own = (info.get_categories() ?? '').split(';');
    const groups = CATEGORIES.filter(([, names]) => names.some(name => own.includes(name))).map(([title]) => title);
    return groups.length > 0 ? groups : [CATEGORIES[0][0]];
}

const Cell = GObject.registerClass(
class Cell extends St.Button {
    _init(app, iconSize) {
        const box = new St.BoxLayout({
            style_class: 'linuxtosh-programa-caixa',
            orientation: Clutter.Orientation.VERTICAL,
        });
        const icon = app.create_icon_texture(iconSize);
        icon.x_align = Clutter.ActorAlign.CENTER;
        box.add_child(icon);
        const label = new St.Label({text: app.get_name(), x_align: Clutter.ActorAlign.CENTER});
        label.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        box.add_child(label);
        super._init({
            style_class: 'linuxtosh-programa',
            accessible_name: app.get_name(),
            button_mask: St.ButtonMask.ONE | St.ButtonMask.THREE,
            child: box,
        });
        this.app = app;
        this.groups = groupsOf(app.get_app_info());
        this.name_folded = fold(app.get_name());
    }

    mark(selected) {
        if (selected)
            this.add_style_pseudo_class('selected');
        else
            this.remove_style_pseudo_class('selected');
    }
});

class ProgramsPanel {
    constructor(glass) {
        this._glass = glass;
        this.isOpen = false;
        this._cells = new Map();
        this._suggested = [];
        this._shown = [];
        this._stale = true;
        this._timer = 0;
        this._category = ALL;

        // Cobre a tela toda para receber o clique fora do painel.
        this._layer = new St.Widget({reactive: true, visible: false});
        this._layer.add_constraint(new Clutter.BindConstraint({
            source: global.stage, coordinate: Clutter.BindCoordinate.SIZE,
        }));
        this._layer.connect('captured-event', (_actor, event) => this._onEvent(event));
        // Ao encerrar a sessão, o Shell destrói a camada antes de avisar que o foco mudou.
        this._layer.connect('destroy', () => {
            this.isOpen = false;
        });
        this._layer.add_child(this._buildPanel());
        Main.uiGroup.add_child(this._layer);
        this._menus = new PopupMenuManager(this._layer, {actionMode: Shell.ActionMode.POPUP});

        const outdated = () => this._outdate();
        Shell.AppSystem.get_default().connectObject('installed-changed', outdated, this);
        ParentalControlsManager.getDefault().connectObject('app-filter-changed', outdated, this);
        St.TextureCache.get_default().connectObject('icon-theme-changed', outdated, this);
        St.Settings.get().connectObject('notify::color-scheme', () => syncStyle(this._panel), this);
        Main.layoutManager.connectObject('monitors-changed', () => this.close(false), this);
        Main.sessionMode.connectObject('updated', () => this.close(false), this);
        global.display.connectObject('notify::focus-window', () => {
            if (global.display.focus_window)
                this.close();
        }, this);
        global.stage.connectObject('notify::key-focus', () => this._onFocus(), this);
        this._preload();
    }

    _buildPanel() {
        this._panel = new St.BoxLayout({
            style_class: 'linuxtosh-programas',
            orientation: Clutter.Orientation.VERTICAL,
        });
        this._panel.set_pivot_point(0.5, 0.5);

        this._entry = new St.Entry({
            style_class: 'linuxtosh-programas-busca',
            hint_text: 'Buscar programas',
            primary_icon: new St.Icon({icon_name: 'system-search-symbolic'}),
            x_expand: true,
        });
        this._entry.clutter_text.connect('text-changed', () => {
            if (this._entry.text)
                this._category = ALL;
            this._filter();
        });
        this._results = new St.BoxLayout({
            style_class: 'linuxtosh-programas-painel',
            orientation: Clutter.Orientation.VERTICAL,
            reactive: true,
        });
        this._results.add_child(this._entry);
        this._panel.add_child(this._results);

        this._pills = new St.BoxLayout({style_class: 'linuxtosh-programas-filtros'});
        this._pillScroll = new St.ScrollView({
            child: this._pills,
            hscrollbar_policy: St.PolicyType.EXTERNAL,
            vscrollbar_policy: St.PolicyType.NEVER,
            reactive: true,
        });
        this._pillScroll.connect('captured-event', (_actor, event) => this._onPillScroll(event));
        this._results.add_child(this._pillScroll);

        this._suggestions = new St.BoxLayout({style_class: 'linuxtosh-programas-sugestoes'});
        this._results.add_child(this._suggestions);
        this._line = new St.Widget({style_class: 'linuxtosh-programas-linha'});
        this._results.add_child(this._line);

        this._layout = new Clutter.GridLayout();
        this._grid = new St.Widget({layout_manager: this._layout});
        this._empty = new St.Label({
            style_class: 'linuxtosh-programas-vazio',
            text: 'Nenhum programa encontrado',
            x_align: Clutter.ActorAlign.CENTER,
        });
        const content = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL});
        content.add_child(this._empty);
        content.add_child(this._grid);
        this._scroll = new St.ScrollView({
            style_class: 'linuxtosh-programas-lista',
            child: content,
            hscrollbar_policy: St.PolicyType.NEVER,
            overlay_scrollbars: true,
            y_expand: true,
        });
        this._results.add_child(this._scroll);
        return this._panel;
    }

    _newCell(app) {
        const cell = new Cell(app, Math.round(ICON_SIZE * this._scale));
        cell.connect('clicked', (_cell, button) => {
            if (button === Clutter.BUTTON_SECONDARY)
                this._showMenu(cell);
            else
                this._launch(cell);
        });
        return cell;
    }

    _outdate() {
        this._stale = true;
        if (this.isOpen && !this._menu?.isOpen)
            this._reload();
        else
            this._preload();
    }

    // Criar todos os ícones na hora do clique atrasaria a abertura.
    _preload() {
        this._timer ||= GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 3, () => {
            if (this._menu?.isOpen)
                return GLib.SOURCE_CONTINUE;
            this._timer = 0;
            if (this._stale)
                this._reload();
            return GLib.SOURCE_REMOVE;
        });
    }

    // Com o painel aberto, a lista nova não pode tirar a pessoa de onde ela estava.
    _reload() {
        const id = this._selected?.app.get_id();
        const suggested = this._suggested.includes(this._selected);
        const position = this._scroll.vadjustment.value;
        this._load();
        const cell = (suggested ? this._suggested : this._shown).find(({app}) => app.get_id() === id);
        if (cell)
            this._select(cell);
        this._scroll.vadjustment.value = position;
    }

    _load() {
        this._stale = false;
        this._scale = this._glass.scale;
        this._dropMenu();
        this._select(null);
        this._shown = [];
        // Os que estão fora do filtro não têm pai, então não somem junto com a grade.
        this._cells.forEach(cell => cell.destroy());
        this._cells.clear();

        const system = Shell.AppSystem.get_default();
        const controls = ParentalControlsManager.getDefault();
        const apps = system.get_installed()
            .filter(info => controls.shouldShowApp(info))
            .map(info => system.lookup_app(info.get_id()))
            .filter(Boolean)
            .sort((a, b) => a.get_name().localeCompare(b.get_name()));
        for (const app of apps)
            this._cells.set(app.get_id(), this._newCell(app));
        this._suggest();
        this._fillPills();
        this._filter();
    }

    _suggest() {
        this._select(null);
        this._suggestions.destroy_all_children();
        const used = Shell.AppUsage.get_default().get_most_used();
        const apps = new Set([...used, ...AppFavorites.getAppFavorites().getFavorites()]);
        this._suggested = [...apps]
            .filter(app => this._cells.has(app.get_id()))
            .slice(0, COLUMNS)
            .map(app => this._newCell(app));
        this._suggested.forEach(cell => this._suggestions.add_child(cell));
    }

    _fillPills() {
        this._pills.destroy_all_children();
        const used = new Set([...this._cells.values()].flatMap(cell => cell.groups));
        this._titles = [ALL, ...CATEGORIES.map(([title]) => title).filter(title => used.has(title))];
        if (!this._titles.includes(this._category))
            this._category = ALL;
        for (const title of this._titles) {
            const label = new St.Label({text: title});
            const pill = new St.Button({
                style_class: 'linuxtosh-programas-filtro', accessible_name: title, child: label,
            });
            label.clutter_text.ellipsize = Pango.EllipsizeMode.NONE;
            pill.connect('clicked', () => this._choose(title));
            this._pills.add_child(pill);
        }
    }

    _choose(title) {
        this._category = title;
        if (this._entry.text)
            this._entry.text = '';
        else
            this._filter();
    }

    _search(text) {
        const usage = Shell.AppUsage.get_default();
        const found = Shell.AppSystem.search(text).flatMap(group => group.sort((a, b) => usage.compare(a, b)));
        // A busca do sistema só olha o começo das palavras.
        const inside = [...this._cells].filter(([, cell]) => cell.name_folded.includes(fold(text))).map(([id]) => id);
        return [...new Set([...found, ...inside])].map(id => this._cells.get(id)).filter(Boolean);
    }

    _filter() {
        const text = this._entry.text.trim();
        this._select(null);
        this._shown = text
            ? this._search(text)
            : [...this._cells.values()].filter(cell => this._category === ALL || cell.groups.includes(this._category));
        this._grid.remove_all_children();
        this._shown.forEach((cell, i) => this._layout.attach(cell, i % COLUMNS, Math.floor(i / COLUMNS), 1, 1));
        this._empty.visible = this._shown.length === 0;
        this._suggestions.visible = !text && this._category === ALL && this._suggested.length > 0;
        this._line.visible = this._suggestions.visible;
        this._scroll.vadjustment.value = 0;
        for (const pill of this._pills.get_children()) {
            pill.checked = pill.accessible_name === this._category;
            if (pill.checked && this.isOpen)
                ensureActorVisibleInScrollView(this._pillScroll, pill);
        }
        if (text && this._shown.length > 0)
            this._select(this._shown[0]);
    }

    _select(cell) {
        this._selected?.mark(false);
        this._selected = cell;
        cell?.mark(true);
        if (this._shown.includes(cell))
            ensureActorVisibleInScrollView(this._scroll, cell);
    }

    _move(horizontal, vertical) {
        const rows = this._suggestions.visible ? [this._suggested] : [];
        for (let i = 0; i < this._shown.length; i += COLUMNS)
            rows.push(this._shown.slice(i, i + COLUMNS));
        if (rows.length === 0)
            return;
        const row = rows.findIndex(cells => cells.includes(this._selected));
        if (row < 0) {
            this._select(rows[0][0]);
            return;
        }
        const column = rows[row].indexOf(this._selected);
        if (vertical) {
            const cells = rows[row + vertical];
            if (cells)
                this._select(cells[Math.min(column, cells.length - 1)]);
            return;
        }
        const flat = rows.flat();
        this._select(flat[flat.indexOf(this._selected) + horizontal] ?? this._selected);
    }

    _onEvent(event) {
        const type = event.type();
        if (type === Clutter.EventType.BUTTON_PRESS || type === Clutter.EventType.TOUCH_BEGIN) {
            const target = global.stage.get_event_actor(event);
            if (this._results.contains(target))
                return Clutter.EVENT_PROPAGATE;
            this.close();
            return Clutter.EVENT_STOP;
        }
        if (type === Clutter.EventType.KEY_PRESS)
            return this._onKey(event);
        return Clutter.EVENT_PROPAGATE;
    }

    // Uma roda de mouse comum só rola na vertical.
    _onPillScroll(event) {
        if (event.type() !== Clutter.EventType.SCROLL)
            return Clutter.EVENT_PROPAGATE;
        const step = {
            [Clutter.ScrollDirection.UP]: -1, [Clutter.ScrollDirection.LEFT]: -1,
            [Clutter.ScrollDirection.DOWN]: 1, [Clutter.ScrollDirection.RIGHT]: 1,
        }[event.get_scroll_direction()];
        if (step)
            this._pillScroll.hadjustment.value += step * 60;
        return Clutter.EVENT_STOP;
    }

    // O foco fica sempre na busca, para continuar digitando depois de andar pela grade.
    _onKey(event) {
        switch (event.get_key_symbol()) {
        case Clutter.KEY_Escape:
            this.close();
            break;
        case Clutter.KEY_Return:
        case Clutter.KEY_KP_Enter:
        case Clutter.KEY_ISO_Enter:
            if (this._selected)
                this._launch(this._selected);
            break;
        case Clutter.KEY_Left:
            this._move(-1, 0);
            break;
        case Clutter.KEY_Right:
            this._move(1, 0);
            break;
        case Clutter.KEY_Up:
            this._move(0, -1);
            break;
        case Clutter.KEY_Down:
            this._move(0, 1);
            break;
        case Clutter.KEY_Tab:
            this._turn(1);
            break;
        case Clutter.KEY_ISO_Left_Tab:
            this._turn(-1);
            break;
        case Clutter.KEY_Menu:
            if (this._selected)
                this._showMenu(this._selected);
            break;
        default:
            return Clutter.EVENT_PROPAGATE;
        }
        return Clutter.EVENT_STOP;
    }

    _turn(step) {
        const count = this._titles.length;
        this._choose(this._titles[(this._titles.indexOf(this._category) + step + count) % count]);
    }

    // Um diálogo do sistema ou o Alt+Tab apareceria atrás do painel.
    _onFocus() {
        const focus = global.stage.key_focus;
        if (!this.isOpen || !focus)
            return;
        const allowed = [this._layer, this._menu?.actor, Main.layoutManager.screenshotUIGroup];
        if (!allowed.some(actor => actor?.contains(focus)))
            this.close();
    }

    _launch(cell) {
        cell.app.activate();
        this.close();
    }

    _showMenu(cell) {
        this._dropMenu();
        this._select(cell);
        const menu = new AppMenu(cell, St.Side.LEFT, {favoritesSection: true, showSingleWindows: true});
        this._menu = menu;
        menu.actor.add_style_class_name('linuxtosh-menu');
        menu.actor.hide();
        Main.uiGroup.add_child(menu.actor);
        this._menus.addMenu(menu);
        menu.setApp(cell.app);
        // O texto do Shell é só "Remover", que parece desinstalar.
        if (AppFavorites.getAppFavorites().isFavorite(cell.app.get_id()))
            menu._toggleFavoriteItem.label.text = 'Desafixar do dock';
        menu.connect('destroy', () => {
            if (this._menu === menu)
                this._menu = null;
        });
        menu.connect('activate', (_menu, item) => {
            if (item !== menu._toggleFavoriteItem)
                this.close();
        });
        menu.open();
    }

    _dropMenu() {
        this._menu?.destroy();
    }

    toggle() {
        if (this.isOpen)
            this.close();
        else
            this.open();
    }

    open() {
        if (this.isOpen)
            return;
        this._entry.text = '';
        this._category = ALL;
        if (this._stale || this._scale !== this._glass.scale) {
            this._load();
        } else {
            this._suggest();
            this._filter();
        }
        this._pillScroll.hadjustment.value = 0;
        syncStyle(this._panel);

        const area = Main.layoutManager.getWorkAreaForMonitor(Main.layoutManager.currentMonitor.index);
        Main.uiGroup.set_child_below_sibling(this._layer, Main.layoutManager.modalDialogGroup);
        this._layer.show();
        const [, , width, height] = this._panel.get_preferred_size();
        this._panel.set_position(
            Math.round(area.x + (area.width - width) / 2),
            Math.round(area.y + Math.max(area.height - height, 0) / 2));

        this._grab = Main.pushModal(this._layer, {actionMode: Shell.ActionMode.NORMAL});
        this.isOpen = true;
        this._entry.grab_key_focus();

        this._panel.remove_all_transitions();
        this._panel.set({opacity: 0, scale_x: 0.96, scale_y: 0.96});
        this._panel.ease({
            opacity: 255, scale_x: 1, scale_y: 1,
            duration: DURATION, mode: Clutter.AnimationMode.EASE_OUT_QUAD,
        });
    }

    close(animate = true) {
        if (!this.isOpen)
            return;
        this.isOpen = false;
        // O menu pode estar no meio do próprio clique; é destruído depois.
        this._menu?.close();
        Main.popModal(this._grab);
        this._grab = null;
        this._panel.remove_all_transitions();
        this._panel.ease({
            opacity: 0, scale_x: 0.96, scale_y: 0.96,
            duration: animate ? DURATION : 0, mode: Clutter.AnimationMode.EASE_OUT_QUAD,
            onComplete: () => this._layer.hide(),
        });
    }

    destroy() {
        this.close(false);
        this._dropMenu();
        if (this._timer)
            GLib.source_remove(this._timer);
        this._panel.remove_all_transitions();
        for (const source of [Shell.AppSystem.get_default(), ParentalControlsManager.getDefault(),
            St.TextureCache.get_default(), St.Settings.get(), Main.layoutManager, Main.sessionMode,
            global.display, global.stage])
            source.disconnectObject(this);
        this._cells.forEach(cell => cell.destroy());
        this._layer.destroy();
    }
}

// O botão da dock e o Super+A pedem a grade à Visão geral; o pedido é desviado antes de ela aparecer.
export class Programs {
    constructor(glass) {
        this.panel = new ProgramsPanel(glass);
        this._injections = new InjectionManager();
        this._idle = 0;
        this._a11y = new Gio.Settings({schema_id: 'org.gnome.desktop.a11y.keyboard'});
        const programs = this;
        this._injections.overrideMethod(Overview.prototype, 'show', original => function (state, ...rest) {
            if (state === ControlsState.APP_GRID && !this.isDummy && !this.visible) {
                programs._defer(() => programs.panel.toggle());
                return;
            }
            programs.panel.close(false);
            original.call(this, state, ...rest);
        });
        this._injections.overrideMethod(ControlsManager.prototype, '_onShowAppsButtonToggled', original => function () {
            // O gesto do touchpad também marca o botão, ao terminar na grade.
            if (this._ignoreShowAppsButtonToggle || this._stateAdjustment.gestureInProgress ||
                !this.dash.showAppsButton.checked) {
                original.call(this);
                return;
            }
            programs._defer(() => {
                programs._waiting = true;
                Main.overview.hide();
            });
        });
        Main.overview.connectObject('showing', () => {
            this._waiting = false;
        }, 'hidden', () => {
            if (this._waiting)
                this.panel.open();
            this._waiting = false;
        }, this);

        this._shellSuper = GObject.signal_handler_find(global.display, {signalId: 'overlay-key'});
        if (this._shellSuper)
            GObject.signal_handler_block(global.display, this._shellSuper);
        global.display.connectObject('overlay-key', () => {
            if (this._a11y.get_boolean('stickykeys-enable'))
                return;
            if (Main.overview.visible)
                Main.overview.hide();
            else
                this.panel.toggle();
        }, this);
    }

    // Desmarcar o botão durante o aviso de que ele mudou repete o aviso, e a dock pediria a grade de novo.
    _defer(action) {
        if (this._releasing)
            return;
        this._idle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            this._idle = 0;
            this._release();
            action();
            return GLib.SOURCE_REMOVE;
        });
    }

    _release() {
        const controls = Main.overview._overview.controls;
        const ignored = controls._ignoreShowAppsButtonToggle;
        const docks = Main.uiGroup.get_children().filter(actor => actor.name === DOCK && actor.dash);
        this._releasing = controls._ignoreShowAppsButtonToggle = true;
        for (const dash of [Main.overview.dash, ...docks.map(dock => dock.dash)])
            dash.showAppsButton.checked = false;
        // Sem isso, a dock acha que a próxima Visão geral foi aberta pelo botão.
        Main.overview.dash.showAppsButton._fromDesktop = false;
        controls._ignoreShowAppsButtonToggle = ignored;
        this._releasing = false;
    }

    destroy() {
        if (this._idle)
            GLib.source_remove(this._idle);
        this._injections.clear();
        Main.overview.disconnectObject(this);
        global.display.disconnectObject(this);
        if (this._shellSuper)
            GObject.signal_handler_unblock(global.display, this._shellSuper);
        this.panel.destroy();
    }
}
