import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// Uma peça nova entra no ajuste ao usar, em stylesheet.css, uma destas cores com rgba() no fundo.
const GLASS = ['44, 46, 58', '74, 76, 90', '243, 244, 248'];
const BAR = '20, 20, 24';
// Já a peça que mantém a cor de menu do Shell entra pelo seletor.
const SHELL_COLORED = ['.linuxtosh-menu .popup-menu-content'];
// A barra translúcida não segura o texto branco sobre um fundo claro; a sombra segura.
const BAR_SHADOW = `
#panel.linuxtosh .panel-button { text-shadow: 0 0 3px rgba(0, 0, 0, 0.75); }
#panel.linuxtosh .panel-button StIcon { icon-shadow: 0 0 3px rgba(0, 0, 0, 0.75); }
`;
const SHELL_COLORS = {light: '250, 250, 251', dark: '54, 54, 58'};

// O nível que falta aqui, "quase", é o próprio stylesheet.css.
const LEVELS = {
    solido: {glass: () => 1, bar: 0.94},
    translucido: {glass: opacity => opacity * 0.9, menu: 0.86},
};

function build(css, level, variant) {
    const {glass, bar, menu} = LEVELS[level];
    const swap = (_match, color, opacity) => {
        const value = GLASS.includes(color) ? glass(Number(opacity)) : bar ?? opacity;
        return `rgba(${color}, ${Number(value).toFixed(2)})`;
    };
    const colors = new RegExp(`rgba\\((${[...GLASS, BAR].join('|')}), ([\\d.]+)\\)`, 'g');
    if (menu) {
        css += `${SHELL_COLORED.join(', ')} { background-color: rgba(${SHELL_COLORS[variant]}, ${menu}); }\n`;
        css += BAR_SHADOW;
    }
    // "StWidget" dá a cada regra um pouco mais de peso: entre pesos iguais, vence a folha carregada antes.
    return css.replace(/\/\*[^]*?\*\//g, '').replace(colors, swap).replace(/([^{}]+)\{/g, (_match, selectors) =>
        `${selectors.split(',').map(selector => `StWidget ${selector.trim()}`).join(', ')} {`);
}

export class Glass {
    constructor(extensionDir) {
        this._source = extensionDir.get_child('stylesheet.css');
        this._options = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_user_config_dir(), 'linuxtosh', 'vidro.json']));
        this._monitor = this._options.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitor.connectObject('changed', () => this._sync(), this);
        St.Settings.get().connectObject(
            'notify::color-scheme', () => this._sync(),
            'notify::shell-color-scheme', () => this._sync(), this);
        this._sync();
    }

    _level() {
        try {
            const [, data] = this._options.load_contents(null);
            const {vidro} = JSON.parse(new TextDecoder().decode(data));
            return Object.hasOwn(LEVELS, vidro) ? vidro : null;
        } catch (error) {
            if (!(error instanceof SyntaxError) && !error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                console.warn(`Linuxtosh: ${error.message}`);
            return null;
        }
    }

    _sync() {
        const level = this._level();
        const name = level && `vidro-${level}-${Main.getStyleVariant()}.css`;
        if (name === this._name)
            return;
        this._unload();
        if (!name)
            return;
        try {
            const folder = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'linuxtosh']);
            GLib.mkdir_with_parents(folder, 0o700);
            const sheet = Gio.File.new_for_path(GLib.build_filenamev([folder, name]));
            const [, data] = this._source.load_contents(null);
            const css = build(new TextDecoder().decode(data), level, Main.getStyleVariant());
            GLib.file_set_contents(sheet.get_path(), css);
            this._theme().load_stylesheet(sheet);
            this._sheet = sheet;
            this._name = name;
        } catch (error) {
            console.warn(`Linuxtosh: ${error.message}`);
        }
    }

    _theme() {
        return St.ThemeContext.get_for_stage(global.stage).get_theme();
    }

    _unload() {
        if (this._sheet)
            this._theme().unload_stylesheet(this._sheet);
        this._sheet = this._name = null;
    }

    destroy() {
        this._monitor.disconnectObject(this);
        this._monitor.cancel();
        St.Settings.get().disconnectObject(this);
        this._unload();
    }
}
