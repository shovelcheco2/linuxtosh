import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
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

const UBUNTU_ICON = '/usr/share/icons/Yaru/scalable/places/start-here-symbolic.svg';
const STORES = ['snap-store_snap-store.desktop', 'org.gnome.Software.desktop'];

const SystemButton = GObject.registerClass(
class SystemButton extends PanelMenu.Button {
    _init(icon) {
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
            // Com o menu aberto o foco sai da janela.
            this._app = Shell.WindowTracker.get_default().focus_app ?? global.display.focus_window?.get_application?.() ?? null;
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

const AppName = GObject.registerClass(
class AppName extends PanelMenu.Button {
    _init() {
        super._init(0, 'Aplicativo em uso', true);
        this.reactive = false;
        this._label = new St.Label({style_class: 'linuxtosh-app', y_align: Clutter.ActorAlign.CENTER});
        this.add_child(this._label);
        const tracker = Shell.WindowTracker.get_default();
        tracker.connectObject('notify::focus-app', () => this._update(tracker), this);
        this._update(tracker);
    }

    _update(tracker) {
        this._label.text = tracker.focus_app?.get_name() ?? '';
    }
});

export default class LinuxtoshExtension extends Extension {
    enable() {
        const {panel} = Main;
        const {activities, dateMenu, quickSettings} = panel.statusArea;
        panel.add_style_class_name('linuxtosh');
        quickSettings.menu.actor.add_style_class_name('linuxtosh-controle');

        this._clock = dateMenu.container;
        this._activities = activities.container;
        // O Shell remonta a barra ao trocar de modo, inclusive no fim do login.
        Main.sessionMode.connectObject('updated', () => this._arrange(), this);
        this._arrange();

        this._system = new SystemButton(this._icon());
        this._appName = new AppName();
        panel.addToStatusArea(`${this.uuid}-sistema`, this._system, 0, 'left');
        panel.addToStatusArea(`${this.uuid}-app`, this._appName, 1, 'left');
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
    }

    disable() {
        const {panel} = Main;
        Main.sessionMode.disconnectObject(this);
        this._system.destroy();
        this._appName.destroy();
        this._system = this._appName = null;

        this._activities = this._clock = null;
        panel._updatePanel();

        panel.statusArea.quickSettings.menu.actor.remove_style_class_name('linuxtosh-controle');
        panel.remove_style_class_name('linuxtosh');
    }
}
