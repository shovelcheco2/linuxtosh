import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GdkPixbuf from 'gi://GdkPixbuf';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import {InjectionManager} from 'resource:///org/gnome/shell/extensions/extension.js';

export const THEME = 'Linuxtosh';

const SAMPLE = 64;
// Medidas dos ícones do MacTahoe: quadro de 56 em 64, com canto de 13.
const TILE = 56 / 64;
const RADIUS = 13 / 64;

// O botão de estilo escuro do Ubuntu troca também o tema de ícones, e sempre pelo Yaru.
export class IconKeeper {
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
        return this._settings.get_string('icon-theme').startsWith(THEME);
    }

    _queue() {
        this._idle ||= GLib.timeout_add(GLib.PRIORITY_DEFAULT, 300, () => {
            this._idle = 0;
            const dark = this._settings.get_string('color-scheme') === 'prefer-dark';
            const theme = `${THEME}-${dark ? 'dark' : 'light'}`;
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

function measure(path) {
    const pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, SAMPLE, SAMPLE, true);
    if (!pixbuf.get_has_alpha())
        return {kind: 'square'};
    const [width, height, stride] = [pixbuf.width, pixbuf.height, pixbuf.rowstride];
    const pixels = pixbuf.get_pixels();
    let [left, top, right, bottom, area, light] = [width, height, -1, -1, 0, 0];
    for (let y = 0; y < height; y++) {
        for (let x = 0; x < width; x++) {
            const i = y * stride + x * 4;
            const alpha = pixels[i + 3] / 255;
            if (alpha < 0.1)
                continue;
            [left, top, right, bottom] = [Math.min(left, x), Math.min(top, y), Math.max(right, x), Math.max(bottom, y)];
            area += alpha;
            light += alpha * (0.3 * pixels[i] + 0.59 * pixels[i + 1] + 0.11 * pixels[i + 2]) / 255;
        }
    }
    if (area === 0)
        return {kind: 'loose', light: 0, size: 1};
    const [w, h] = [right - left + 1, bottom - top + 1];
    const fill = area / (w * h);
    const size = Math.max(w, h) / SAMPLE;
    const regular = Math.abs(w - h) <= 3;
    if (regular && fill > 0.985)
        return {kind: 'square', size};
    if (regular && fill > 0.88)
        return {kind: 'ready', size};
    if (regular && fill > 0.74 && fill < 0.82) {
        // A cor perto da borda completa o quadro em volta do círculo.
        const i = (top + 3) * stride + Math.round((left + right) / 2) * 4;
        if (pixels[i + 3] > 250)
            return {kind: 'circle', size, color: `rgb(${pixels[i]}, ${pixels[i + 1]}, ${pixels[i + 2]})`};
    }
    return {kind: 'loose', size, light: light / area};
}

export class UniformIcons {
    constructor() {
        this._cache = new Map();
        this._tinted = false;
        this._file = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_user_config_dir(), 'linuxtosh', 'icones.json']));
        this._monitor = this._file.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitor.connectObject('changed', () => {
            this._load();
            this._refresh();
        }, this);
        this._load();
        this._settings = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        this._settings.connectObject('changed::accent-color', () => {
            if (this._tinted)
                this._refresh();
        }, this);
        this._theme = new St.IconTheme();
        this._injections = new InjectionManager();
        const uniform = this;
        this._injections.overrideMethod(Shell.App.prototype, 'create_icon_texture', original => function (size) {
            const texture = original.call(this, size);
            try {
                return uniform._tint(uniform._dress(this, size, texture));
            } catch (error) {
                console.warn(`Linuxtosh: ícone de ${this.get_id()}: ${error.message}`);
                return texture;
            }
        });
        this._refresh();
    }

    _refresh() {
        St.TextureCache.get_default().emit('icon-theme-changed');
    }

    _load() {
        this._tinted = false;
        try {
            const [, data] = this._file.load_contents(null);
            this._tinted = JSON.parse(new TextDecoder().decode(data)).estilo === 'tingido';
        } catch (error) {
            if (!(error instanceof SyntaxError) && !error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                console.warn(`Linuxtosh: ${error.message}`);
        }
    }

    _tint(actor) {
        if (this._tinted && St.Settings.get().gtk_icon_theme.startsWith(THEME)) {
            const [accent] = St.ThemeContext.get_for_stage(global.stage).get_accent_color();
            // Clareada, para a cor não sumir nos ícones escuros.
            const [red, green, blue] = [accent.red, accent.green, accent.blue]
                .map(value => Math.round(value + (255 - value) * 0.35));
            const tint = new Cogl.Color({red, green, blue, alpha: 255});
            actor.add_effect(new Clutter.ColorizeEffect({tint}));
        }
        return actor;
    }

    _dress(app, size, texture) {
        // Abaixo disso, como nas listas de menu, o quadro só tiraria espaço do desenho.
        if (size < 24 || !St.Settings.get().gtk_icon_theme.startsWith(THEME))
            return texture;
        const icon = app.get_icon();
        const path = icon instanceof Gio.FileIcon
            ? icon.get_file().get_path()
            : icon && this._theme.lookup_by_gicon(icon, SAMPLE, 0)?.get_filename();
        if (!path || path.includes(`/icons/${THEME}`))
            return texture;

        if (!this._cache.has(path))
            this._cache.set(path, measure(path));
        const shape = this._cache.get(path);
        if (shape.kind === 'loose') {
            const name = app.get_name().toLowerCase().replaceAll(' ', '-');
            const known = this._theme.lookup_icon(name, SAMPLE, 0)?.get_filename();
            if (known?.includes(`/icons/${THEME}`))
                return new St.Icon({gicon: Gio.icon_new_for_string(known), icon_size: size});
        }
        return this._tile(shape, path, size);
    }

    _tile({kind, size: used = 1, light, color}, path, size) {
        const {scale_factor: scale} = St.ThemeContext.get_for_stage(global.stage);
        const side = Math.round(size * TILE);
        const gicon = Gio.icon_new_for_string(path);
        const box = new St.Bin({
            width: size * scale, height: size * scale,
            x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
        });
        if (kind === 'ready') {
            box.child = new St.Icon({gicon, icon_size: Math.min(size, Math.round(side / used))});
            return box;
        }
        const tile = new St.Bin({
            width: side * scale, height: side * scale,
            x_align: Clutter.ActorAlign.CENTER, y_align: Clutter.ActorAlign.CENTER,
        });
        let style = `border-radius: ${Math.round(size * RADIUS)}px;`;
        if (kind === 'square') {
            style += `background-image: url("${GLib.filename_to_uri(path, null)}"); background-size: cover;`;
        } else {
            const background = color ?? (light > 0.62 ? '#2b2d36' : '#f3f4f8');
            style += `background-color: ${background};`;
            tile.child = new St.Icon({gicon, icon_size: Math.round(side * (kind === 'circle' ? 1 : 0.76) / used)});
        }
        tile.style = style;
        box.child = tile;
        return box;
    }

    destroy() {
        this._monitor.disconnectObject(this);
        this._monitor.cancel();
        this._settings.disconnectObject(this);
        this._injections.clear();
        this._refresh();
    }
}
