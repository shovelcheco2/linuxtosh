import GLib from 'gi://GLib';
import St from 'gi://St';

import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as AppDisplay from 'resource:///org/gnome/shell/ui/appDisplay.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import {DOCK} from './aumento.js';

const STYLE = 'linuxtosh-dock';
const LIGHT = 'linuxtosh-raiz-claro';
const APPS_ICON = 'view-app-grid';
const SMALLEST = 16;

class DockLook {
    constructor(dock) {
        const {dash} = dock;
        this._dock = dock;
        this._injections = new InjectionManager();
        const look = this;

        // As folgas acompanham o ícone; medidas com o ícone já encolhido, a dock cheia ficaria trocando de tamanho.
        this._injections.overrideMethod(dash, '_adjustIconSize', original => function (...args) {
            const largest = this._availableIconSizes.at(-1);
            look._setSize(largest);
            // O Ubuntu rola a dock cheia, e a ponta fica cortada; aqui ela encolhe de um em um pixel.
            const sizes = this._availableIconSizes;
            this._availableIconSizes = Array.from({length: Math.max(largest - SMALLEST, 0) + 1},
                (_item, i) => Math.min(SMALLEST, largest) + i);
            original.apply(this, args);
            this._availableIconSizes = sizes;
            look._setSize(this.iconSize);
            // Refazer a dock no meio da animação do separador o deixaria com a altura antiga.
            this._separator?.remove_all_transitions();
            this._separator?.set_size(...this._isHorizontal ? [-1, this.iconSize] : [this.iconSize, -1]);
        });
        this._injections.overrideMethod(dash._showAppsIcon.icon, 'createIcon', original => function (size) {
            const icon = original.call(this, size);
            if (St.Settings.get().gtk_icon_theme.startsWith('Linuxtosh'))
                icon.icon_name = APPS_ICON;
            return icon;
        });

        dash.add_style_class_name(STYLE);
        this._setSize(dash.iconSize);
        this._redrawApps();
        dash._adjustIconSize();
        dash._queueRedisplay();
    }

    _setSize(size) {
        this._dock.dash.style = `font-size: ${size}px;`;
    }

    _redrawApps() {
        const {icon} = this._dock.dash._showAppsIcon;
        icon._createIconTexture(icon.iconSize);
    }

    recolor() {
        // A dock do Ubuntu guarda a cor do fundo e só a relê quando o tema muda.
        if (this._dock.mapped)
            this._dock._themeManager?.updateCustomTheme();
    }

    destroy() {
        const {dash} = this._dock;
        this._injections.clear();
        dash.remove_style_class_name(STYLE);
        dash.style = null;
        this._redrawApps();
        dash._adjustIconSize();
        dash._queueRedisplay();
        this.recolor();
    }
}

export class DockStyle {
    constructor() {
        this._looks = new Map();
        this._injections = new InjectionManager();
        // Fora do pixel inteiro o ponto sai borrado.
        this._injections.overrideMethod(AppDisplay.AppIcon.prototype, '_updateDotStyle', original => function () {
            original.call(this);
            this._dot.translationY = Math.round(this._dot.translationY);
        });
        St.Settings.get().connectObject(
            'notify::color-scheme', () => this._queueVariant(),
            'notify::shell-color-scheme', () => this._queueVariant(), this);
        // A dock do Ubuntu é recriada ao mudar opções ou monitores.
        Main.uiGroup.connectObject('child-added', () => this._scan(), this);
        this._syncVariant();
        this._scan();
    }

    _queueVariant() {
        this._idle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
            this._idle = 0;
            this._syncVariant();
            return GLib.SOURCE_REMOVE;
        });
    }

    _syncVariant() {
        // Na raiz porque as etiquetas da dock e os avisos ficam fora dela.
        if (Main.getStyleVariant() === 'light')
            Main.uiGroup.add_style_class_name(LIGHT);
        else
            Main.uiGroup.remove_style_class_name(LIGHT);
        this._looks.forEach(look => look.recolor());
    }

    _scan() {
        // Separadas antes de mexer: refazer os ícones troca as etiquetas que estão na mesma lista.
        const docks = Main.uiGroup.get_children().filter(actor => actor.name === DOCK && actor.dash);
        for (const dock of docks) {
            if (this._looks.has(dock))
                continue;
            const look = new DockLook(dock);
            this._looks.set(dock, look);
            look.recolor();
            dock.connectObject('destroy', () => this._looks.delete(dock), this);
        }
    }

    destroy() {
        if (this._idle)
            GLib.source_remove(this._idle);
        this._idle = 0;
        this._injections.clear();
        St.Settings.get().disconnectObject(this);
        Main.uiGroup.disconnectObject(this);
        Main.uiGroup.remove_style_class_name(LIGHT);
        for (const [dock, look] of this._looks) {
            dock.disconnectObject(this);
            look.destroy();
        }
        this._looks.clear();
    }
}
