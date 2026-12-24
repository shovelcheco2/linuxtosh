import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {blurMenu} from './desfoque.js';

// Nestes, Ctrl+C e Ctrl+Z interrompem o que está rodando. O Herdr não se declara como terminal.
const TERMINALS = ['herdr-app.desktop'];

// Um programa com defeito pode exportar um menu sem fim.
const MAX_DEPTH = 6;
const MAX_ITEMS = 1000;
const MAX_TITLE = 60;

const NEW_WINDOW = ['new-window', 'NewWindow', 'new_window', 'newwindow', 'new-empty-window'];

// Cada programa dá às ações o nome que quer; estes são os que se repetem.
const ABOUT = ['app.about', 'win.about', 'app.show-about', 'win.show-about'];
const PREFERENCES = ['app.preferences', 'win.preferences', 'win.show-preferences', 'app.show-preferences',
    'app.settings', 'win.settings'];
const HELP = ['app.help', 'win.help', 'app.show-help', 'win.show-help'];
const SHORTCUTS = ['app.shortcuts', 'win.shortcuts', 'win.show-help-overlay', 'app.show-help-overlay',
    'win.show-keyboard-shortcuts', 'app.show-shortcuts', 'win.show-shortcuts'];
const UNDO = ['win.undo', 'app.undo'];
const REDO = ['win.redo', 'app.redo'];

const NEW = [
    ['Nova aba', 'win.new-tab', 'app.new-tab'],
    ['Nova janela nesta pasta', 'app.clone-window'],
    ['Novo documento', 'win.new-document', 'app.new-document', 'win.new-draft', 'app.new-draft'],
    ['Novo item…', 'win.new-item'],
    ['Nova imagem de disco…', 'app.new_disk_image'],
];
const OPEN = [
    ['Abrir…', 'win.open', 'app.open', 'win.open-file', 'app.open-file', 'win.open-document', 'app.open-document'],
    ['Analisar pasta…', 'win.scan-folder'],
    ['Anexar imagem de disco…', 'app.attach_disk_image'],
    ['Reabrir aba fechada', 'win.restore-tab', 'win.undo-close-tab', 'win.reopen-closed-tab'],
];
const SAVE = [
    ['Salvar', 'win.save', 'app.save'],
    ['Salvar como…', 'win.save-as', 'app.save-as'],
    ['Salvar uma cópia…', 'win.save-copy', 'win.save-a-copy'],
    ['Importar…', 'win.import-file', 'win.import', 'app.import'],
    ['Exportar…', 'win.file-export', 'win.export', 'app.export'],
    ['Mostrar na pasta', 'win.open-containing-folder', 'win.show-in-folder', 'win.show-in-files'],
    ['Propriedades', 'win.properties', 'win.show-properties', 'win.document-properties'],
];
const PRINT = [['Imprimir…', 'win.print', 'app.print']];
const CLOSE_TAB = [
    ['Fechar aba', 'win.close-current-view', 'win.close-tab', 'app.close-tab'],
    ['Fechar outras abas', 'win.close-other-tabs'],
];
const FIND = [
    ['Buscar…', 'win.find', 'win.search', 'win.show-search', 'win.begin-search', 'win.toggle-search'],
    ['Buscar e substituir…', 'win.find-replace', 'win.show-replace'],
];
const RECENTS = [['Limpar itens recentes', 'app.clear-history', 'win.clear-recent', 'app.clear-recent']];
const VIEW = [
    [['Recarregar', 'win.reload', 'win.refresh', 'app.reload']],
    [
        ['Barra lateral', 'win.toggle-sidebar', 'win.show-sidebar', 'win.toggle-side-pane'],
        ['Todas as abas', 'win.tab-overview', 'win.show-tab-overview'],
    ],
    [
        ['Voltar', 'win.go-back', 'win.back'],
        ['Avançar', 'win.go-forward', 'win.forward'],
        ['Ir para a pasta pessoal', 'win.go-home'],
    ],
    [
        ['Aumentar zoom', 'win.zoom-in', 'app.zoom-in'],
        ['Reduzir zoom', 'win.zoom-out', 'app.zoom-out'],
        ['Tamanho original', 'win.zoom-one', 'win.zoom-normal', 'win.zoom-reset', 'app.zoom-reset'],
        ['Ajustar à janela', 'win.zoom-fit', 'win.zoom-best-fit', 'win.zoom-to-fit'],
    ],
    [
        ['Girar à esquerda', 'win.rotate-ccw', 'win.rotate-left', 'win.rotate-counterclockwise'],
        ['Girar à direita', 'win.rotate-cw', 'win.rotate-right', 'win.rotate-clockwise'],
    ],
];
const CHOICES = [
    ['win.active-chart', [['Gráfico de anéis', 'rings'], ['Gráfico de blocos', 'treemap']]],
];
const STYLES = [['Automática', 'default'], ['Clara', 'force-light'], ['Escura', 'force-dark']];
const TABS = [
    ['Mostrar aba anterior', 'win.previous-tab', 'win.tab-previous', 'win.go-previous-tab'],
    ['Mostrar próxima aba', 'win.next-tab', 'win.tab-next', 'win.go-next-tab'],
    ['Mover aba para a esquerda', 'win.tab-move-left', 'win.move-tab-left'],
    ['Mover aba para a direita', 'win.tab-move-right', 'win.move-tab-right'],
    ['Mover aba para nova janela', 'win.tab-move-new-window', 'win.detach-tab'],
];

// Os programas não exportam os atalhos; só entram aqui os conferidos.
const ACCELS = {
    'org.gnome.Nautilus.desktop': {
        'app.new-window': '<Control>n',
        'app.preferences': '<Control>comma',
        'app.help': 'F1',
        'win.new-tab': '<Control>t',
        'win.restore-tab': '<Control><Shift>t',
        'win.close-current-view': '<Control>w',
        'win.undo': '<Control>z',
        'win.redo': '<Control><Shift>z',
    },
};

const KEY_NAMES = {
    Control: 'Ctrl', Ctrl: 'Ctrl', Primary: 'Ctrl', Mod1: 'Alt', Meta: 'Super', comma: ',', period: '.',
    question: '?', slash: '/', plus: '+', minus: '-', equal: '=', Left: '←', Right: '→', Up: '↑', Down: '↓',
    Page_Up: 'PgUp', Page_Down: 'PgDn', Return: 'Enter', space: 'Espaço', BackSpace: 'Backspace',
};

function shortcutText(accel) {
    const parts = accel?.match(/<[^>]+>|[^<>]+/g) ?? [];
    return parts.map(part => part.replace(/[<>]/g, ''))
        .map(part => KEY_NAMES[part] ?? (part.length === 1 ? part.toUpperCase() : part)).join('+');
}

function plainLabel(text) {
    const label = text.replace(/__|_/g, found => found === '__' ? '_' : '');
    return label.length > MAX_TITLE ? `${label.slice(0, MAX_TITLE - 1)}…` : label;
}

function isAlive(window) {
    return Boolean(window?.get_compositor_private());
}

// Com um menu aberto o foco sai da janela; aqui fica a última que o teve.
class Focus {
    constructor(changed) {
        this._changed = changed;
        global.display.connectObject('notify::focus-window', () => this.update(), this);
        Shell.WindowTracker.get_default().connectObject('notify::focus-app', () => this.update(), this);
        Main.overview.connectObject('hidden', () => this.update(), this);
        this._read();
    }

    update() {
        if (Main.modalCount === 0)
            this._read();
    }

    _read() {
        this.window = global.display.focus_window;
        this.app = Shell.WindowTracker.get_default().focus_app;
        this._changed(this);
    }

    windows() {
        return this.app?.get_windows().filter(window => !window.skip_taskbar) ?? [];
    }

    isTerminal() {
        const categories = this.app?.get_app_info()?.get_categories() ?? '';
        return categories.split(';').includes('TerminalEmulator') || TERMINALS.includes(this.app?.get_id());
    }

    destroy() {
        global.display.disconnectObject(this);
        Main.overview.disconnectObject(this);
        Shell.WindowTracker.get_default().disconnectObject(this);
    }
}

// Ações do programa em foco. O Shell já mantém o grupo por D-Bus, com cópia local e sem esperar resposta.
class Actions {
    constructor(app, window) {
        this._group = app?.action_group ?? null;
        this._hasWindow = Boolean(window?.gtk_window_object_path);
        this._accels = ACCELS[app?.get_id()] ?? {};
    }

    has(name) {
        // Um diálogo sem ações próprias deixaria à vista as da janela anterior.
        return Boolean(this._group?.has_action(name)) && (this._hasWindow || !name.startsWith('win.'));
    }

    find(names) {
        return names.find(name => this.has(name) && this._group.get_action_parameter_type(name) === null);
    }

    item(title, name, target = null, accel = this._accels[name]) {
        const known = this.has(name);
        const state = known ? this._group.get_action_state(name) : null;
        const type = state?.get_type_string();
        let check;
        if (target)
            check = state ? state.equal(target) : undefined;
        else if (type === 'b')
            check = state.get_boolean();
        return {
            title, check, shortcut: shortcutText(accel),
            enabled: known && this._group.get_action_enabled(name),
            run: () => this._group.activate_action(name, target),
        };
    }

    known(title, names) {
        const name = this.find(names);
        return name ? this.item(title, name) : null;
    }

    list(table) {
        return table.map(([title, ...names]) => this.known(title, names));
    }

    choice(name, options) {
        if (!this.has(name) || this._group.get_action_parameter_type(name)?.dup_string() !== 's')
            return [];
        return options.map(([title, value]) => this.item(title, name, GLib.Variant.new_string(value)));
    }
}

// Barra de menus exportada pelo programa. O conteúdo chega aos poucos; cada chegada pede nova leitura.
class ExportedBar {
    constructor(window, changed) {
        const {gtk_unique_bus_name: bus, gtk_menubar_object_path: path} = window ?? {};
        this._changed = changed;
        this._models = [];
        this._root = bus && path ? Gio.DBusMenuModel.get(Gio.DBus.session, bus, path) : null;
    }

    read(actions) {
        const previous = this._models;
        this._models = [];
        this._count = 0;
        const menus = this._root ? this._sections(this._root, actions, 0).flat().filter(item => item.sections) : [];
        previous.forEach(model => model.disconnectObject(this));
        this._models.forEach(model => model.connectObject('items-changed', () => this._changed(), this));
        return menus;
    }

    _sections(model, actions, depth) {
        this._models.push(model);
        const sections = [[]];
        for (let i = 0; i < model.get_n_items() && this._count < MAX_ITEMS && depth < MAX_DEPTH; i++) {
            this._count++;
            const section = model.get_item_link(i, Gio.MENU_LINK_SECTION);
            if (section) {
                sections.push(...this._sections(section, actions, depth + 1), []);
                continue;
            }
            const item = this._item(model, i, actions, depth);
            if (item)
                sections.at(-1).push(item);
        }
        return sections;
    }

    _item(model, index, actions, depth) {
        const read = name => model.get_item_attribute_value(index, name, null);
        const text = name => {
            const value = read(name);
            return value?.is_of_type(new GLib.VariantType('s')) ? value.get_string()[0] : '';
        };
        const title = plainLabel(text('label'));
        const name = text('action');
        const hidden = text('hidden-when');
        const submenu = model.get_item_link(index, Gio.MENU_LINK_SUBMENU);
        if (submenu)
            return title ? {title, sections: this._sections(submenu, actions, depth + 1)} : null;
        const item = actions.item(title, name, read('target'), text('accel'));
        if (!title || hidden === 'macos-menubar' || hidden === 'action-missing' && !actions.has(name) ||
            hidden === 'action-disabled' && !item.enabled)
            return null;
        return item;
    }

    destroy() {
        this._models.forEach(model => model.disconnectObject(this));
        this._models = [];
        this._root = null;
    }
}

const Submenu = GObject.registerClass(
class Submenu extends PopupMenu.PopupSubMenuMenuItem {
    _init(title, parent) {
        super._init(title);
        this._owner = parent;
        this.menu._setOpenedSubMenu = PopupMenu.PopupMenu.prototype._setOpenedSubMenu;
    }

    // O Shell só admite um submenu aberto por menu, e abrir o de dentro fecharia o de fora.
    _getTopMenu() {
        return this._owner instanceof PopupMenu.PopupSubMenu ? this._owner : super._getTopMenu();
    }
});

function fillMenu(menu, sections) {
    const filled = sections.map(items => items.filter(Boolean)).filter(items => items.length);
    const hasChecks = filled.flat().some(item => item.check !== undefined);
    for (const [index, items] of filled.entries()) {
        if (index)
            menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        for (const spec of items) {
            const item = spec.sections ? new Submenu(spec.title, menu) : new PopupMenu.PopupMenuItem(spec.title);
            menu.addMenuItem(item);
            if (hasChecks)
                item.setOrnament(spec.check ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE);
            if (spec.sections) {
                fillMenu(item.menu, spec.sections);
                item.setSensitive(!item.menu.isEmpty());
                continue;
            }
            item.setSensitive(spec.enabled ?? true);
            item.connect('activate', () => spec.run());
            if (spec.shortcut) {
                item.add_child(new St.Label({text: spec.shortcut, style_class: 'linuxtosh-atalho', x_expand: true,
                    x_align: Clutter.ActorAlign.END, y_align: Clutter.ActorAlign.CENTER}));
            }
        }
    }
}

const BarMenu = GObject.registerClass(
class BarMenu extends PanelMenu.Button {
    _init(read) {
        super._init(0, '');
        this.label = new St.Label({y_align: Clutter.ActorAlign.CENTER});
        this.add_child(this.label);
        this.label_actor = this.label;

        // O Shell se recusa a abrir um menu vazio, por isso ele é montado antes, e não ao abrir.
        const {open} = this.menu;
        this.menu.open = (...options) => {
            if (!this.menu.isOpen) {
                this.menu.removeAll();
                fillMenu(this.menu, read());
            }
            open.apply(this.menu, options);
        };
    }
});

export class ProgramMenus {
    constructor(uuid, firstIndex, glass) {
        this._glass = glass;
        this._uuid = uuid;
        this._firstIndex = firstIndex;
        this._buttons = [];
        this._menus = [];
        this._wmKeys = new Gio.Settings({schema_id: 'org.gnome.desktop.wm.keybindings'});
        // As teclas enviadas logo depois de criar o teclado se perdem.
        this._keyboard = Clutter.get_default_backend().get_default_seat()
            .create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        this.focus = new Focus(focus => this._follow(focus));
    }

    _follow({app, window}) {
        this._forget();
        this._bar = new ExportedBar(window, () => this._queue());
        // Os atalhos de pasta da dock ganham foco sem grupo de ações, e nesse caso esta chamada derruba o Shell.
        if (app?.action_group && isAlive(window))
            app.update_window_actions(window);
        this._group = app?.action_group ?? null;
        this._group?.connectObject('action-added', () => this._queue(), 'action-removed', () => this._queue(), this);
        this._queue();
    }

    _forget() {
        this._group?.disconnectObject(this);
        this._bar?.destroy();
        this._group = this._bar = null;
    }

    _queue() {
        this._idle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._idle = 0;
            // Trocar títulos debaixo de um menu aberto o tiraria do lugar; ao fechar, tudo é lido de novo.
            if (!this._buttons.some(button => button.menu.isOpen))
                this._show();
            return GLib.SOURCE_REMOVE;
        });
    }

    _show() {
        this._menus = this.focus.app ? this._read() : [];
        while (this._buttons.length < this._menus.length)
            this._addButton();
        for (const [index, button] of this._buttons.entries()) {
            const title = this._menus[index]?.title ?? '';
            if (button.label.text !== title)
                button.label.text = title;
            button.container.visible = index < this._menus.length;
        }
    }

    _addButton() {
        const index = this._buttons.length;
        const button = new BarMenu(() => {
            // O estado de cada ação é o do momento de abrir; os títulos continuam os que estão na barra.
            const {title} = this._menus[index];
            const now = this._read();
            return (now[index]?.title === title ? now[index] : this._menus[index]).sections;
        });
        button.menu.actor.add_style_class_name('linuxtosh-menu');
        blurMenu(button.menu, this._glass);
        if (!index)
            button.label.add_style_class_name('linuxtosh-app');
        button.menu.connect('open-state-changed', (_menu, open) => {
            if (!open)
                this._queueFocus();
        });
        this._buttons.push(button);
        Main.panel.addToStatusArea(`${this._uuid}-menu-${index}`, button, this._firstIndex + index, 'left');
    }

    _queueFocus() {
        this._focusIdle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._focusIdle = 0;
            if (this.focus.window !== global.display.focus_window)
                this.focus.update();
            this._queue();
            return GLib.SOURCE_REMOVE;
        });
    }

    _read() {
        const {app, window} = this.focus;
        const actions = new Actions(app, window);
        const exported = this._bar.read(actions);
        const own = [{title: app.get_name(), sections: this._appSections(actions)}];
        const windowMenu = {title: 'Janela', sections: this._windowSections(actions)};
        if (exported.length) {
            const titles = exported.map(({title}) => title.toLowerCase());
            if (titles.includes('janela') || titles.includes('window'))
                return [...own, ...exported];
            const help = ['ajuda', 'help'].includes(titles.at(-1)) ? exported.splice(-1) : [];
            return [...own, ...exported, windowMenu, ...help];
        }
        return [
            ...own,
            {title: 'Arquivo', sections: this._fileSections(actions)},
            {title: 'Editar', sections: this._editSections(actions)},
            {title: 'Visualizar', sections: this._viewSections(actions)},
            windowMenu,
            {title: 'Ajuda', sections: [[
                actions.known(`Ajuda de ${app.get_name()}`, HELP),
                actions.known('Atalhos do teclado', SHORTCUTS),
            ]]},
        ].filter(({sections}) => sections.flat().some(Boolean));
    }

    _appSections(actions) {
        const {focus} = this;
        const {app} = focus;
        const name = app.get_name();
        const workspace = global.workspace_manager.get_active_workspace();
        const here = () => global.get_window_actors().map(actor => actor.meta_window)
            .filter(window => !window.skip_taskbar && window.located_on_workspace(workspace));
        const own = focus.windows();
        const hideable = here().filter(window => !own.includes(window) && window.can_minimize() && !window.minimized);
        const hidden = here().filter(window => window.minimized);
        return [
            [actions.known(`Sobre ${name}`, ABOUT)],
            [
                actions.known('Ajustes…', PREFERENCES),
                actions.known('Ajustes de busca…', ['app.search-settings']),
            ],
            [
                {title: `Ocultar ${name}`, enabled: own.some(window => window.can_minimize()),
                    run: () => own.filter(isAlive).forEach(window => window.minimize())},
                {title: 'Ocultar outros', enabled: hideable.length > 0,
                    run: () => hideable.filter(isAlive).forEach(window => window.minimize())},
                {title: 'Mostrar tudo', enabled: hidden.length > 0,
                    run: () => hidden.filter(isAlive).forEach(window => window.unminimize())},
            ],
            [{title: `Encerrar ${name}`, run: () => app.request_quit()}],
        ];
    }

    _fileSections(actions) {
        const {app, window} = this.focus;
        const info = app.get_app_info();
        const extras = info?.list_actions() ?? [];
        // O Shell supõe que todo programa abre outra janela; os de instância única só voltam para a mesma.
        const newWindow = extras.find(id => NEW_WINDOW.includes(id));
        // O mesmo item pode vir do programa em execução, que tem preferência, e do lançador.
        const covered = {
            'new-tab': ['app.new-tab', 'win.new-tab'], quit: ['app.quit'],
            preferences: PREFERENCES, about: ABOUT, help: HELP,
        };
        const launchers = extras.filter(id => id !== newWindow && !actions.find(covered[id] ?? []));
        return [
            [
                newWindow || actions.find(['app.new-window']) ? {
                    title: 'Nova janela',
                    shortcut: shortcutText(ACCELS[app.get_id()]?.['app.new-window']),
                    run: () => newWindow && newWindow !== 'new-window'
                        ? app.launch_action(newWindow, global.get_current_time(), -1)
                        : app.open_new_window(-1),
                } : null,
                ...actions.list(NEW),
                ...launchers.map(id => ({
                    title: plainLabel(info.get_action_name(id).replace(/_/g, '__')),
                    run: () => app.launch_action(id, global.get_current_time(), -1),
                })),
            ],
            actions.list(OPEN),
            [
                ...actions.list(CLOSE_TAB),
                {title: 'Fechar janela', enabled: Boolean(window?.can_close()),
                    shortcut: this._shortcut('close'),
                    run: () => isAlive(window) && window.delete(global.get_current_time())},
            ],
            actions.list(SAVE),
            actions.list(PRINT),
        ];
    }

    _editSections(actions) {
        if (this.focus.isTerminal()) {
            return [
                [this._keys('Copiar', '<Control><Shift>c'), this._keys('Colar', '<Control><Shift>v')],
                actions.list(FIND),
            ];
        }
        return [
            [
                actions.known('Desfazer', UNDO) ?? this._keys('Desfazer', '<Control>z'),
                actions.known('Refazer', REDO) ?? this._keys('Refazer', '<Control><Shift>z'),
            ],
            [
                this._keys('Recortar', '<Control>x'),
                this._keys('Copiar', '<Control>c'),
                this._keys('Colar', '<Control>v'),
                this._keys('Selecionar tudo', '<Control>a'),
            ],
            actions.list(FIND),
            actions.list(RECENTS),
        ];
    }

    _viewSections(actions) {
        const style = actions.choice('win.interface-style', STYLES);
        return [
            ...VIEW.map(table => actions.list(table)),
            ...CHOICES.map(([name, options]) => actions.choice(name, options)),
            [style.length ? {title: 'Aparência', sections: [style]} : null],
            [this._fullscreen()],
        ];
    }

    _fullscreen() {
        const {window} = this.focus;
        if (!window)
            return null;
        const full = window.is_fullscreen();
        return {
            title: full ? 'Sair da tela cheia' : 'Usar tela cheia', enabled: full || window.resizeable,
            shortcut: this._shortcut('toggle-fullscreen'),
            run: () => isAlive(window) && (full ? window.unmake_fullscreen() : window.make_fullscreen()),
        };
    }

    _windowSections(actions) {
        const {window} = this.focus;
        const others = this.focus.windows().map(other => ({
            title: plainLabel((other.title || this.focus.app.get_name()).replace(/_/g, '__')),
            check: other === window, run: () => isAlive(other) && Main.activateWindow(other),
        }));
        if (!window)
            return [others];
        const maximized = window.is_maximized();
        return [
            [
                {title: 'Minimizar', enabled: window.can_minimize(), shortcut: this._shortcut('minimize'),
                    run: () => isAlive(window) && window.minimize()},
                {title: maximized ? 'Restaurar tamanho' : 'Maximizar', enabled: window.can_maximize(),
                    shortcut: this._shortcut('toggle-maximized'),
                    run: () => isAlive(window) && (maximized ? window.unmaximize() : window.maximize())},
            ],
            [
                {title: 'Encostar à esquerda', enabled: window.resizeable, run: () => this._tile(window, false)},
                {title: 'Encostar à direita', enabled: window.resizeable, run: () => this._tile(window, true)},
                this._fullscreen(),
            ],
            actions.list(TABS),
            others,
        ];
    }

    _tile(window, right) {
        if (!isAlive(window))
            return;
        if (window.is_fullscreen())
            window.unmake_fullscreen();
        if (window.is_maximized())
            window.unmaximize();
        const {x, y, width, height} = window.get_work_area_current_monitor();
        const half = Math.floor(width / 2);
        window.move_resize_frame(true, right ? x + half : x, y, right ? width - half : half, height);
    }

    _shortcut(name) {
        return shortcutText(this._wmKeys.get_strv(name)[0]);
    }

    _keys(title, accel) {
        const {window} = this.focus;
        const run = () => {
            // Só depois de o menu fechar as teclas chegam à janela.
            this._clearKeys();
            this._keysTimeout = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
                this._keysTimeout = 0;
                if (Main.modalCount === 0 && window && global.display.focus_window === window)
                    this._press(accel);
                return GLib.SOURCE_REMOVE;
            });
        };
        return {title, shortcut: shortcutText(accel), enabled: Boolean(window), run};
    }

    _press(accel) {
        const keys = [Clutter.KEY_Control_L];
        if (accel.includes('<Shift>'))
            keys.push(Clutter.KEY_Shift_L);
        keys.push(Clutter[`KEY_${accel.at(-1)}`]);
        const time = GLib.get_monotonic_time();
        for (const key of keys)
            this._keyboard.notify_keyval(time, key, Clutter.KeyState.PRESSED);
        for (const key of keys.toReversed())
            this._keyboard.notify_keyval(time, key, Clutter.KeyState.RELEASED);
    }

    _clearKeys() {
        if (this._keysTimeout)
            GLib.source_remove(this._keysTimeout);
        this._keysTimeout = 0;
    }

    destroy() {
        this._clearKeys();
        this.focus.destroy();
        this._forget();
        this._buttons.forEach(button => button.destroy());
        // Fechar um menu aberto, acima, ainda agenda uma leitura.
        for (const source of [this._idle, this._focusIdle]) {
            if (source)
                GLib.source_remove(source);
        }
        this._idle = this._focusIdle = 0;
        this._buttons = this._menus = [];
        this._keyboard = this._wmKeys = null;
    }
}
