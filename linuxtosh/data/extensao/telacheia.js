import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Meta from 'gi://Meta';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Layout from 'resource:///org/gnome/shell/ui/layout.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const PRESSURE = 60;
const PRESSURE_TIMEOUT = 1000;
const SLIDE = 180;
const CHECK_INTERVAL = 200;
const MARGIN = 6;

/** Em tela cheia, encostar o ponteiro no topo traz a barra, que some quando ele sai dela. */
export class FullscreenPanel {
    constructor() {
        // A barra cobre os botões da janela, então o verde vem nela.
        this._exit = new St.Button({
            style_class: 'linuxtosh-sair-telacheia', accessible_name: 'Sair da tela cheia', visible: false,
            can_focus: true, y_align: Clutter.ActorAlign.CENTER,
            child: new St.Icon({icon_name: 'view-restore-symbolic', icon_size: 8}),
        });
        this._exit.connect('clicked', () => this._leave());
        Main.panel._leftBox.add_child(this._exit);
        Main.layoutManager.connectObject('monitors-changed', () => this._sync(), this);
        global.display.connectObject('in-fullscreen-changed', () => this._sync(), this);
        this._sync();
    }

    get _monitor() {
        return Main.layoutManager.primaryMonitor;
    }

    _sync() {
        this._dropBarrier();
        if (!this._monitor?.inFullscreen) {
            this._finish();
            return;
        }
        const {POSITIVE_X, NEGATIVE_X, POSITIVE_Y} = Meta.BarrierDirection;
        const {x, y, width} = this._monitor;
        this._barrier = new Meta.Barrier({
            backend: global.backend, x1: x, x2: x + width, y1: y, y2: y,
            // Sem os lados, o ponteiro que já estava no topo não consegue sair dele em diagonal.
            directions: POSITIVE_Y | POSITIVE_X | NEGATIVE_X,
        });
        this._pressure = new Layout.PressureBarrier(PRESSURE, PRESSURE_TIMEOUT, Shell.ActionMode.NORMAL);
        this._pressure.connect('trigger', () => this._show());
        this._pressure.addBarrier(this._barrier);
    }

    _dropBarrier() {
        if (!this._barrier)
            return;
        this._pressure.destroy();
        this._barrier.destroy();
        this._pressure = this._barrier = null;
    }

    _show() {
        if (this._timer || !this._monitor?.inFullscreen || Main.overview.visible)
            return;
        // Sem isto a janela em tela cheia vai direto para o monitor e cobre a barra.
        global.compositor.disable_unredirect();
        const {panelBox} = Main.layoutManager;
        // Desliza a barra dentro da caixa, porque mover a caixa mudaria a área útil das outras janelas.
        Main.panel.translation_y = -panelBox.height;
        Main.panel.add_style_class_name('linuxtosh-telacheia');
        Main.panel._leftBox.set_child_at_index(this._exit, 0);
        this._exit.show();
        panelBox.show();
        this._slide(0);
        this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, CHECK_INTERVAL, () => this._check());
    }

    _leave() {
        const windows = global.display.sort_windows_by_stacking(
            global.workspace_manager.get_active_workspace().list_windows());
        windows.findLast(window => window.fullscreen && window.is_on_primary_monitor())?.unmake_fullscreen();
    }

    _check() {
        const [, y] = global.get_pointer();
        const inside = y <= this._monitor.y + Main.layoutManager.panelBox.height + MARGIN;
        // Enquanto há menu aberto o modo deixa de ser o normal.
        if (inside || Main.actionMode !== Shell.ActionMode.NORMAL) {
            if (this._leaving) {
                this._leaving = false;
                this._slide(0);
            }
        } else if (!this._leaving) {
            this._leaving = true;
            this._slide(-Main.layoutManager.panelBox.height, () => this._finish());
        }
        return GLib.SOURCE_CONTINUE;
    }

    _slide(position, onComplete) {
        Main.panel.ease({
            translation_y: position, duration: SLIDE, mode: Clutter.AnimationMode.EASE_OUT_QUAD, onComplete,
        });
    }

    _finish() {
        if (!this._timer)
            return;
        GLib.source_remove(this._timer);
        this._timer = 0;
        this._leaving = false;
        Main.panel.remove_transition('translation-y');
        Main.panel.translation_y = 0;
        Main.panel.remove_style_class_name('linuxtosh-telacheia');
        this._exit.hide();
        global.compositor.enable_unredirect();
        Main.layoutManager._updateVisibility();
    }

    destroy() {
        Main.layoutManager.disconnectObject(this);
        global.display.disconnectObject(this);
        this._dropBarrier();
        this._finish();
        this._exit.destroy();
    }
}
