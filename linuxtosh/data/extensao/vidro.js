import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// Uma peça nova entra no ajuste ao usar, em stylesheet.css, uma destas cores com rgba() no fundo.
const GLASS = ['44, 46, 58', '74, 76, 90', '66, 65, 72', '92, 91, 99', '243, 244, 248'];
const BAR = '20, 20, 24';
// Já a peça que mantém a cor de menu do Shell entra pelo seletor.
const SHELL_COLORED = ['.linuxtosh-menu .popup-menu-content'];
const SHELL_COLORS = {light: '250, 250, 251', dark: '54, 54, 58'};

// "quase" é o próprio stylesheet.css, que só precisa de outra folha quando muda o tamanho.
const LEVELS = {
    quase: {glass: opacity => opacity},
    solido: {glass: () => 1, bar: 0.94},
    translucido: {glass: opacity => opacity * 0.9, menu: 0.86},
};

// As medidas de stylesheet.css são para telas baixas. A largura não conta: numa ultrawide, exageraria. Nestes degraus,
// as peças da Central fecham em pixels inteiros.
const SCALES = [[2000, 1.5], [1200, 1.25]];
// A barra e os menus crescem metade, para a letra não passar da dos programas.
const HALF = /#panel|\.linuxtosh-menu/;
const TEXT_ROOTS = ['#panel.linuxtosh', '.linuxtosh-menu', '.linuxtosh-agenda', '.linuxtosh-central', '.linuxtosh-programas'];
// O contorno de 1 px não cresce; o que falta dele entra na medida.
const OUTLINED = /^\.linuxtosh-(larga|redonda|musica|regua)$/;

function screenScale() {
    const monitor = Main.layoutManager.primaryMonitor;
    if (!monitor)
        return 1;
    const height = monitor.height / St.ThemeContext.get_for_stage(global.stage).scale_factor;
    return SCALES.find(([from]) => height >= from)?.[1] ?? 1;
}

function resize(css, scale) {
    const scaleOf = selectors => HALF.test(selectors) ? (scale + 1) / 2 : scale;
    const rules = css.replace(/([^{}]+)\{([^{}]*)\}/g, (rule, selectors, body) => {
        if (selectors.includes('#dash'))
            return rule;
        const factor = scaleOf(selectors);
        let resized = body.replace(/(\d+(?:\.\d+)?)px/g, (length, value) =>
            value <= 2 ? length : `${Number((value * factor).toFixed(2))}px`);
        if (OUTLINED.test(selectors.trim())) {
            resized = resized.replace(/\b(width|height): ([\d.]+)px/g, (_match, side, value) =>
                `${side}: ${Number(value) + 2 * (factor - 1)}px`);
        }
        return `${selectors}{${resized}}`;
    });
    return TEXT_ROOTS.map(root => `${root} { font-size: ${scaleOf(root)}em; }\n`).join('') + rules;
}

function build(css, level, variant, scale) {
    const {glass, bar, menu} = LEVELS[level];
    const swap = (_match, color, opacity) => {
        const value = GLASS.includes(color) ? glass(Number(opacity)) : bar ?? opacity;
        return `rgba(${color}, ${Number(value).toFixed(2)})`;
    };
    const colors = new RegExp(`rgba\\((${[...GLASS, BAR].join('|')}), ([\\d.]+)\\)`, 'g');
    if (menu) {
        css += `${SHELL_COLORED.join(', ')} { background-color: rgba(${SHELL_COLORS[variant]}, ${menu}); }\n`;
    }
    // "StWidget" dá a cada regra um pouco mais de peso: entre pesos iguais, vence a folha carregada antes.
    css = css.replace(/\/\*[^]*?\*\//g, '').replace(colors, swap);
    if (scale !== 1)
        css = resize(css, scale);
    return css.replace(/([^{}]+)\{/g, (_match, selectors) =>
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
        Main.layoutManager.connectObject('monitors-changed', () => this._sync(), this);
        St.ThemeContext.get_for_stage(global.stage).connectObject(
            'notify::scale-factor', () => this._sync(), this);
        this._sync();
    }

    get blurs() {
        return this._level() === 'translucido';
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
        const level = this._level() ?? 'quase';
        this.scale = screenScale();
        const plain = level === 'quase' && this.scale === 1;
        const name = plain ? null : `vidro-${level}-${Main.getStyleVariant()}-${this.scale}.css`;
        if (name === (this._name ?? null))
            return;
        this._unload();
        if (!name)
            return;
        try {
            const folder = GLib.build_filenamev([GLib.get_user_runtime_dir(), 'linuxtosh']);
            GLib.mkdir_with_parents(folder, 0o700);
            const sheet = Gio.File.new_for_path(GLib.build_filenamev([folder, name]));
            const [, data] = this._source.load_contents(null);
            const css = build(new TextDecoder().decode(data), level, Main.getStyleVariant(), this.scale);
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
        Main.layoutManager.disconnectObject(this);
        St.ThemeContext.get_for_stage(global.stage).disconnectObject(this);
        this._unload();
    }
}
