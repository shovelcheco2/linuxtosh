import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Dialog from 'resource:///org/gnome/shell/ui/dialog.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as ModalDialog from 'resource:///org/gnome/shell/ui/modalDialog.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as SystemActions from 'resource:///org/gnome/shell/misc/systemActions.js';

import {Agenda, Central} from './central.js';

const UBUNTU_ICON = '/usr/share/icons/Yaru/scalable/places/start-here-symbolic.svg';
const ICONS = 'Linuxtosh';
const STORES = ['snap-store_snap-store.desktop', 'org.gnome.Software.desktop'];

// Nestes, Ctrl+C e Ctrl+Z interrompem o que está rodando. O Herdr não se declara como terminal.
const TERMINALS = ['herdr-app.desktop'];

const SystemButton = GObject.registerClass(
class SystemButton extends PanelMenu.Button {
    _init(icon, focus) {
        super._init(0, 'Sistema');
        this.add_child(new St.Icon({gicon: icon, style_class: 'system-status-icon'}));

        this._addApp('Sobre este computador', ['gnome-about-panel.desktop']);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._addApp('Configurações', ['org.gnome.Settings.desktop']);
        this._addApp('Loja de aplicativos', STORES);
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._quit = this.menu.addAction('Forçar encerrar', () => this._confirmQuit(this._app));
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

        const system = SystemActions.getDefault();
        this._power = [
            [this.menu.addAction('Suspender', () => system.activateSuspend()), 'canSuspend'],
            [this.menu.addAction('Reiniciar…', () => system.activateRestart()), 'canRestart'],
            [this.menu.addAction('Desligar…', () => system.activatePowerOff()), 'canPowerOff'],
        ];
        this._powerSeparator = new PopupMenu.PopupSeparatorMenuItem();
        this.menu.addMenuItem(this._powerSeparator);
        this._session = [
            [this.menu.addAction('Bloquear tela', () => system.activateLockScreen()), 'canLockScreen'],
            [this.menu.addAction('Encerrar sessão…', () => system.activateLogout()), 'canLogout'],
        ];

        this.menu.connect('open-state-changed', (_menu, open) => {
            if (!open)
                return;
            system.forceUpdate();
            for (const [item, property] of [...this._power, ...this._session])
                item.visible = system[property];
            this._powerSeparator.visible = this._power.some(([item]) => item.visible);
            this._app = focus.app;
            this._quit.label.text = this._app ? `Forçar encerrar ${this._app.get_name()}…` : 'Forçar encerrar';
            this._quit.setSensitive(this._app !== null);
        });
    }

    _addApp(title, ids) {
        const app = ids.map(id => Shell.AppSystem.get_default().lookup_app(id)).find(found => found);
        if (app)
            this.menu.addAction(title, () => app.activate());
    }

    _confirmQuit(app) {
        const dialog = new ModalDialog.ModalDialog();
        dialog.contentLayout.add_child(new Dialog.MessageDialogContent({
            title: `Forçar o encerramento de ${app.get_name()}?`,
            description: 'O que não foi salvo será perdido.',
        }));
        dialog.setButtons([
            {label: 'Cancelar', action: () => dialog.close(), key: Clutter.KEY_Escape, default: true},
            {
                label: 'Forçar encerrar',
                action: () => {
                    dialog.close();
                    for (const window of app.get_windows())
                        window.kill();
                },
            },
        ]);
        dialog.open();
    }
});

// Com um menu aberto o foco sai da janela; aqui fica a última que o teve.
class Focus {
    constructor(changed) {
        this._changed = changed;
        global.display.connectObject('notify::focus-window', () => this._update(), this);
        Shell.WindowTracker.get_default().connectObject('notify::focus-app', () => this._update(), this);
        this._read();
    }

    _update() {
        if (Main.modalCount === 0)
            this._read();
    }

    _read() {
        this.window = global.display.focus_window;
        this.app = Shell.WindowTracker.get_default().focus_app;
        this._changed();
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
        Shell.WindowTracker.get_default().disconnectObject(this);
    }
}

const AppMenu = GObject.registerClass(
class AppMenu extends PanelMenu.Button {
    _init(title, fill) {
        super._init(0, title);
        this.label = new St.Label({text: title, y_align: Clutter.ActorAlign.CENTER});
        this.add_child(this.label);

        // O Shell se recusa a abrir um menu vazio, por isso ele é montado antes, e não ao abrir.
        const {open} = this.menu;
        this.menu.open = (...options) => {
            if (!this.menu.isOpen) {
                this.menu.removeAll();
                fill(this.menu);
            }
            open.apply(this.menu, options);
        };
    }
});

// O botão de estilo escuro do Ubuntu troca também o tema de ícones, e sempre pelo Yaru.
class IconKeeper {
    constructor() {
        this._settings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._ours = this._isOurs();
        this._settings.connectObject(
            'changed::color-scheme', () => this._queue(),
            'changed::icon-theme', () => {
                // Durante a troca de estilo o Yaru chega antes da correção; não é escolha de ninguém.
                if (!this._idle)
                    this._ours = this._isOurs();
            }, this);
    }

    _isOurs() {
        return this._settings.get_string('icon-theme').startsWith(ICONS);
    }

    _queue() {
        this._idle ||= GLib.timeout_add(GLib.PRIORITY_DEFAULT, 300, () => {
            this._idle = 0;
            const dark = this._settings.get_string('color-scheme') === 'prefer-dark';
            const theme = `${ICONS}-${dark ? 'dark' : 'light'}`;
            if (this._ours && this._settings.get_string('icon-theme') !== theme)
                this._settings.set_string('icon-theme', theme);
            return GLib.SOURCE_REMOVE;
        });
    }

    destroy() {
        this._settings.disconnectObject(this);
        if (this._idle)
            GLib.source_remove(this._idle);
    }
}

export default class LinuxtoshExtension extends Extension {
    enable() {
        const {panel} = Main;
        const {activities, dateMenu, quickSettings} = panel.statusArea;
        panel.add_style_class_name('linuxtosh');
        this._central = new Central(quickSettings, dateMenu._messageList._messageView._mediaSource);
        this._agenda = new Agenda(dateMenu);
        this._iconKeeper = new IconKeeper();

        this._clock = dateMenu.container;
        this._activities = activities.container;
        // O Shell remonta a barra ao trocar de modo, inclusive no fim do login.
        Main.sessionMode.connectObject('updated', () => this._arrange(), this);
        this._arrange();

        this._menus = [
            new AppMenu('', menu => this._fillApp(menu)),
            new AppMenu('Arquivo', menu => this._fillFile(menu)),
            new AppMenu('Editar', menu => this._fillEdit(menu)),
            new AppMenu('Janela', menu => this._fillWindow(menu)),
        ];
        this._menus[0].label.add_style_class_name('linuxtosh-app');
        this._focus = new Focus(() => this._showApp());
        // As teclas enviadas logo depois de criar o teclado se perdem.
        this._keyboard = Clutter.get_default_backend().get_default_seat()
            .create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
        this._system = new SystemButton(this._icon(), this._focus);
        for (const [index, button] of [this._system, ...this._menus].entries()) {
            button.menu.actor.add_style_class_name('linuxtosh-menu');
            panel.addToStatusArea(`${this.uuid}-${index}`, button, index, 'left');
        }
        this._showApp();

        // Outras extensões põem ícones depois ou devolvem o relógio ao começo da caixa.
        panel._rightBox.connectObject('child-added', () => this._queueClock(), this);
    }

    _showApp() {
        const {app} = this._focus ?? {};
        this._menus[0].label.text = app?.get_name() ?? '';
        for (const button of this._menus)
            button.container.visible = Boolean(app);
    }

    _fillApp(menu) {
        const {app} = this._focus;
        const name = app.get_name();
        if (app.action_group?.has_action('app.preferences')) {
            menu.addAction('Ajustes…', () => app.action_group.activate_action('app.preferences', null));
            menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        }
        menu.addAction(`Ocultar ${name}`, () => this._focus.windows().forEach(window => window.minimize()));
        menu.addAction('Ocultar outros', () => {
            const own = this._focus.windows();
            for (const actor of global.get_window_actors()) {
                const window = actor.meta_window;
                if (!own.includes(window) && window.can_minimize() && window.located_on_workspace(global.workspace_manager.get_active_workspace()))
                    window.minimize();
            }
        });
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        menu.addAction(`Encerrar ${name}`, () => app.request_quit());
    }

    _fillFile(menu) {
        const {app, window} = this._focus;
        const open = menu.addAction('Nova janela', () => app.open_new_window(-1));
        open.setSensitive(app.can_open_new_window());
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        const close = menu.addAction('Fechar janela', () => window.delete(global.get_current_time()));
        close.setSensitive(Boolean(window?.can_close()));
    }

    _fillEdit(menu) {
        const {KEY_Control_L: ctrl, KEY_Shift_L: shift} = Clutter;
        if (this._focus.isTerminal()) {
            this._addKeys(menu, 'Copiar', [ctrl, shift, Clutter.KEY_c]);
            this._addKeys(menu, 'Colar', [ctrl, shift, Clutter.KEY_v]);
            return;
        }
        this._addKeys(menu, 'Desfazer', [ctrl, Clutter.KEY_z]);
        this._addKeys(menu, 'Refazer', [ctrl, shift, Clutter.KEY_z]);
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        this._addKeys(menu, 'Recortar', [ctrl, Clutter.KEY_x]);
        this._addKeys(menu, 'Copiar', [ctrl, Clutter.KEY_c]);
        this._addKeys(menu, 'Colar', [ctrl, Clutter.KEY_v]);
        this._addKeys(menu, 'Selecionar tudo', [ctrl, Clutter.KEY_a]);
    }

    _addKeys(menu, title, keys) {
        const {window} = this._focus;
        const item = menu.addAction(title, () => {
            // Só depois de o menu fechar as teclas chegam à janela.
            this._keysTimeout = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 250, () => {
                this._keysTimeout = 0;
                if (Main.modalCount === 0 && window && global.display.focus_window === window)
                    this._press(keys);
                return GLib.SOURCE_REMOVE;
            });
        });
        const names = {[Clutter.KEY_Control_L]: 'Ctrl', [Clutter.KEY_Shift_L]: 'Shift'};
        const text = keys.map(key => names[key] ?? String.fromCharCode(key).toUpperCase()).join('+');
        item.add_child(new St.Label({text, style_class: 'linuxtosh-atalho', x_expand: true,
            x_align: Clutter.ActorAlign.END, y_align: Clutter.ActorAlign.CENTER}));
    }

    _press(keys) {
        const time = GLib.get_monotonic_time();
        for (const key of keys)
            this._keyboard.notify_keyval(time, key, Clutter.KeyState.PRESSED);
        for (const key of keys.toReversed())
            this._keyboard.notify_keyval(time, key, Clutter.KeyState.RELEASED);
    }

    _fillWindow(menu) {
        const {window} = this._focus;
        menu.addAction('Minimizar', () => window.minimize()).setSensitive(Boolean(window?.can_minimize()));
        const zoom = window?.is_maximized() ? 'Restaurar tamanho' : 'Maximizar';
        menu.addAction(zoom, () => window.is_maximized() ? window.unmaximize() : window.maximize())
            .setSensitive(Boolean(window?.can_maximize()));
        menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        for (const other of this._focus.windows()) {
            const item = menu.addAction(other.title ?? '', () => Main.activateWindow(other));
            item.setOrnament(other === window ? PopupMenu.Ornament.CHECK : PopupMenu.Ornament.NONE);
        }
    }

    _queueClock() {
        this._clockIdle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._clockIdle = 0;
            // Mudar só a ordem não emite child-added, então não há disputa com quem escuta esse sinal.
            if (this._clock.get_parent() === Main.panel._rightBox)
                Main.panel._rightBox.set_child_above_sibling(this._clock, null);
            return GLib.SOURCE_REMOVE;
        });
    }

    // Pelo caminho, porque o nome start-here muda de desenho conforme o tema de ícones.
    _icon() {
        const ubuntu = Gio.File.new_for_path(UBUNTU_ICON);
        const own = this.dir.get_child('linuxtosh-symbolic.svg');
        return new Gio.FileIcon({file: ubuntu.query_exists(null) ? ubuntu : own});
    }

    _arrange() {
        this._clock.get_parent()?.remove_child(this._clock);
        Main.panel._rightBox.add_child(this._clock);
        this._activities.hide();
        this._queueClock();
    }

    disable() {
        const {panel} = Main;
        Main.sessionMode.disconnectObject(this);
        panel._rightBox.disconnectObject(this);
        this._central.destroy();
        this._agenda.destroy();
        this._iconKeeper.destroy();
        this._central = this._agenda = this._iconKeeper = null;
        for (const source of [this._clockIdle, this._keysTimeout]) {
            if (source)
                GLib.source_remove(source);
        }
        this._clockIdle = this._keysTimeout = 0;
        this._focus.destroy();
        for (const button of [this._system, ...this._menus])
            button.destroy();
        this._system = this._menus = this._focus = this._keyboard = null;

        this._activities = this._clock = null;
        panel._updatePanel();

        panel.remove_style_class_name('linuxtosh');
    }
}
