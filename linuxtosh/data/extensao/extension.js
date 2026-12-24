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

import {blurMenu} from './desfoque.js';
import {DockMagnifier} from './aumento.js';
import {Agenda, Central} from './central.js';
import {DockStyle} from './dock.js';
import {IconKeeper, UniformIcons} from './icones.js';
import {Indicators} from './indicadores.js';
import {ProgramMenus} from './menus.js';
import {Programs} from './programas.js';
import {FullscreenPanel} from './telacheia.js';
import {Glass} from './vidro.js';

const UBUNTU_ICON = '/usr/share/icons/Yaru/scalable/places/start-here-symbolic.svg';
const STORES = ['snap-store_snap-store.desktop', 'org.gnome.Software.desktop'];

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

export default class LinuxtoshExtension extends Extension {
    enable() {
        const {panel} = Main;
        const {activities, dateMenu, quickSettings} = panel.statusArea;
        panel.add_style_class_name('linuxtosh');
        this._glass = new Glass(this.dir);
        const {_mediaSource: media} = dateMenu._messageList._messageView;
        this._central = new Central(quickSettings, media, this.dir, this._glass);
        this._indicators = new Indicators(this.uuid, quickSettings, this._central, this._glass,
            new Gio.FileIcon({file: this.dir.get_child('central-symbolic.svg')}));
        this._agenda = new Agenda(dateMenu, this._glass);
        this._iconKeeper = new IconKeeper();
        this._uniformIcons = new UniformIcons();
        this._dockStyle = new DockStyle();
        this._magnifier = new DockMagnifier();
        this._programs = new Programs(this._glass);
        this._fullscreen = new FullscreenPanel();

        this._clock = dateMenu.container;
        this._activities = activities.container;
        // O Shell remonta a barra ao trocar de modo, inclusive no fim do login.
        Main.sessionMode.connectObject('updated', () => this._arrange(), this);
        this._arrange();

        this._programMenus = new ProgramMenus(this.uuid, 1, this._glass);
        this._system = new SystemButton(this._icon(), this._programMenus.focus);
        this._system.menu.actor.add_style_class_name('linuxtosh-menu');
        blurMenu(this._system.menu, this._glass);
        panel.addToStatusArea(this.uuid, this._system, 0, 'left');

        // Outras extensões põem ícones depois ou devolvem o relógio ao começo da caixa.
        panel._rightBox.connectObject('child-added', () => this._queueClock(), this);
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
        this._indicators.arrange();
        this._queueClock();
    }

    disable() {
        const {panel} = Main;
        Main.sessionMode.disconnectObject(this);
        panel._rightBox.disconnectObject(this);
        this._fullscreen.destroy();
        this._fullscreen = null;
        this._indicators.destroy();
        this._indicators = null;
        this._central.destroy();
        this._agenda.destroy();
        this._iconKeeper.destroy();
        this._programs.destroy();
        this._magnifier.destroy();
        this._dockStyle.destroy();
        this._glass.destroy();
        this._glass = null;
        this._uniformIcons.destroy();
        this._central = this._agenda = this._iconKeeper = this._uniformIcons = this._magnifier = null;
        this._dockStyle = null;
        this._programs = null;
        if (this._clockIdle)
            GLib.source_remove(this._clockIdle);
        this._clockIdle = 0;
        this._programMenus.destroy();
        this._system.destroy();
        this._programMenus = this._system = null;

        this._activities = this._clock = null;
        panel._updatePanel();

        panel.remove_style_class_name('linuxtosh');
    }
}
