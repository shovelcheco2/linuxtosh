import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export const DOCK = 'dashtodockContainer';
// Até quantos ícones de distância do ponteiro o aumento alcança.
const REACH = 2.5;
// Em milissegundos, para os arquivos de opções que ainda não trazem a duração.
const DURATION = 120;

// A dock corta o que passa da borda, por isso os ícones aumentados são cópias acima dela, e o fundo, atrás.
// Os originais ficam invisíveis no lugar e continuam recebendo os cliques.
class DockWave {
    constructor(dock, owner) {
        this._dock = dock;
        this._owner = owner;
        this._area = dock._box;
        this._strength = new St.Adjustment({actor: this._area, lower: 0, upper: 1, value: 0});
        this._strengthId = this._strength.connect('notify::value', () => this._update());
        this._area.connectObject(
            'captured-event', (_actor, event) => {
                if (event.type() === Clutter.EventType.MOTION)
                    this._move(event.get_coords()[0]);
                return Clutter.EVENT_PROPAGATE;
            },
            'notify::hover', () => {
                if (!this._area.hover)
                    this._ease(0);
            }, this);
    }

    _move(x) {
        if (this._owner.amount === 0 || !this._dock.has_style_class_name('bottom'))
            return;
        this._x = x;
        if (!this._active) {
            this._active = true;
            this._ease(1);
        }
        this._update();
    }

    _ease(value) {
        if (value === 0)
            this._active = false;
        this._strength.ease(value, {duration: this._owner.duration, mode: Clutter.AnimationMode.EASE_OUT_QUAD});
    }

    _read() {
        const {dash} = this._dock;
        // Recém-criado, o item ainda não tem posição e estragaria a conta de todos.
        const children = [dash._showAppsIcon, ...dash._box.get_children()].filter(
            item => item?.visible && !Number.isNaN(item.get_transformed_position()[0]));
        return children.map(item => {
            const icon = (item.child?.icon ?? item.icon)?.icon;
            // Ao entrar ou sair da dock o ícone passa pelo tamanho zero, e a conta divide pela largura.
            const texture = icon?.width > 0 && icon.get_transformed_size()[0] > 0 ? icon : null;
            const badge = item.child?._iconContainer?.get_children().find(
                actor => actor.child?.has_style_class_name?.('notification-badge'))?.child ?? null;
            return {item, texture, badge, app: item.child?.app ?? null};
        });
    }

    _build(entries) {
        this._clear();
        let top = this._dock;
        while (top.get_parent() !== Main.uiGroup)
            top = top.get_parent();
        this._layer = new Clutter.Actor({reactive: false});
        Main.uiGroup.insert_child_above(this._layer, top);
        const {_background: background} = this._dock.dash;
        this._backdrop = new Clutter.Clone({source: background});
        Main.uiGroup.insert_child_below(this._backdrop, top);
        background.opacity = 0;

        const {scale_factor: scale} = St.ThemeContext.get_for_stage(global.stage);
        this._entries = entries;
        for (const entry of entries) {
            entry.item.connectObject('destroy', () => {
                this._entries = this._entries.filter(other => other !== entry);
            }, this._layer);
            if (!entry.texture)
                continue;
            entry.texture.connectObject('destroy', () => {
                entry.texture = undefined;
            }, this._layer);
            // Desenhada já no tamanho maior, para não borrar ao crescer.
            const size = Math.round(entry.texture.width / scale * (1 + this._owner.amount));
            entry.copy = entry.app
                ? entry.app.create_icon_texture(size)
                : new Clutter.Clone({source: entry.texture, width: size * scale, height: size * scale});
            entry.copySize = size * scale;
            this._layer.add_child(entry.copy);
            entry.texture.opacity = 0;
        }
        // Depois de todos os ícones, para o vizinho aumentado não cobrir o contador.
        for (const entry of entries.filter(({badge}) => badge)) {
            // Um clone sairia com a borda serrilhada.
            entry.badgeCopy = new St.Label({
                style_class: 'linuxtosh-contador', style: entry.badge.style,
                width: entry.badge.width, height: entry.badge.height,
            });
            entry.badge.bind_property('text', entry.badgeCopy, 'text', GObject.BindingFlags.SYNC_CREATE);
            this._layer.add_child(entry.badgeCopy);
            entry.badge.opacity = 0;
            entry.badge.connectObject('destroy', () => {
                entry.badge = undefined;
                entry.badgeCopy.destroy();
                entry.badgeCopy = null;
            }, this._layer);
        }
        this._dock.dash.add_style_class_name('linuxtosh-aumento');
    }

    _update() {
        // Ao mudar uma opção, o Ubuntu tira a dock da tela e cria outra, às vezes com a animação em curso.
        if (!this._dock.get_stage())
            return;
        const strength = this._strength.value;
        if (strength === 0 || this._owner.amount === 0) {
            this._clear();
            return;
        }
        const entries = this._read();
        const same = this._layer && entries.length === this._entries.length &&
            entries.every((entry, i) =>
                ['item', 'texture', 'badge'].every(key => entry[key] === this._entries[i][key]));
        if (!same)
            this._build(entries);

        const icons = this._entries.filter(entry => entry.copy);
        for (const entry of icons) {
            const [x, y] = entry.texture.get_transformed_position();
            entry.x = x - entry.item.translation_x;
            entry.y = y;
            [entry.width, entry.height] = entry.texture.get_transformed_size();
            const distance = Math.abs(entry.x + entry.width / 2 - this._x) / (entry.width * REACH);
            const wave = distance < 1 ? (1 + Math.cos(Math.PI * distance)) / 2 : 0;
            entry.scale = 1 + this._owner.amount * strength * wave;
        }

        // Quanto cada ponto se afasta do ponteiro; o ponto sob ele não sai do lugar, então o clique acerta o
        // ícone visto.
        const shift = point => {
            const [from, to] = [Math.min(point, this._x), Math.max(point, this._x)];
            const extra = icons.reduce((sum, {x, width, scale}) =>
                sum + Math.max(0, Math.min(to, x + width) - Math.max(from, x)) * (scale - 1), 0);
            return point < this._x ? -extra : extra;
        };

        for (const entry of this._entries) {
            const {item, copy} = entry;
            const [itemX] = item.get_transformed_position();
            const center = copy ? entry.x + entry.width / 2 : itemX - item.translation_x + item.width / 2;
            const moved = shift(center);
            item.translation_x = moved;
            if (!copy)
                continue;
            const size = entry.width * entry.scale;
            const rise = entry.height * (entry.scale - 1);
            copy.set_scale(size / entry.copySize, size / entry.copySize);
            const [left, top] = [center + moved - size / 2, entry.y - rise];
            copy.set_position(left, top);
            if (entry.badgeCopy) {
                // O número ampliado sai borrado: só o centro acompanha o ícone, em pixel inteiro.
                const [x, y] = entry.badge.get_transformed_position();
                const [halfWidth, halfHeight] = [entry.badge.width / 2, entry.badge.height / 2];
                entry.badgeCopy.set_position(
                    Math.round(left + (x - moved - entry.x + halfWidth) * entry.scale - halfWidth),
                    Math.round(top + (y - entry.y + halfHeight) * entry.scale - halfHeight));
            }
            if (item.label)
                item.label.translation_y = -rise;
        }

        const background = this._dock.dash._background;
        const [left, top] = background.get_transformed_position();
        const right = left + background.width;
        const start = left + shift(left);
        this._backdrop.set_position(start, top);
        this._backdrop.set_size(right + shift(right) - start, background.height);
    }

    _clear() {
        if (!this._layer)
            return;
        for (const {item, texture, badge} of this._entries) {
            item.translation_x = 0;
            if (texture)
                texture.opacity = 255;
            if (badge)
                badge.opacity = 255;
            if (item.label)
                item.label.translation_y = 0;
        }
        const {dash} = this._dock;
        dash._background.opacity = 255;
        dash.remove_style_class_name('linuxtosh-aumento');
        this._dropLayers();
    }

    _dropLayers() {
        this._layer?.destroy();
        this._backdrop?.destroy();
        this._layer = this._backdrop = this._entries = null;
    }

    stop() {
        this._active = false;
        this._strength.remove_transition('value');
        this._strength.value = 0;
        this._clear();
    }

    // A dock pode ser destruída a qualquer momento; nesse caso só as camadas ainda são nossas.
    abandon() {
        this._strength.disconnect(this._strengthId);
        this._strength.remove_transition('value');
        this._area.disconnectObject(this);
        this._dropLayers();
    }

    destroy() {
        this.stop();
        this._area.disconnectObject(this);
    }
}

export class DockMagnifier {
    constructor() {
        this.amount = 0;
        this.duration = DURATION;
        this._waves = new Map();
        this._file = Gio.File.new_for_path(
            GLib.build_filenamev([GLib.get_user_config_dir(), 'linuxtosh', 'dock.json']));
        this._monitor = this._file.monitor_file(Gio.FileMonitorFlags.NONE, null);
        this._monitor.connectObject('changed', () => this._load(), this);
        this._load();

        // A dock do Ubuntu é recriada ao mudar opções ou monitores.
        Main.uiGroup.connectObject('child-added', () => this._scan(), this);
        Main.overview.connectObject('item-drag-begin', () => this._waves.forEach(wave => wave.stop()), this);
        this._scan();
    }

    _load() {
        let percent = 0, duration = DURATION;
        try {
            const [, data] = this._file.load_contents(null);
            const options = JSON.parse(new TextDecoder().decode(data));
            percent = Number(options.aumento);
            duration = Number(options.duracao) || DURATION;
        } catch (error) {
            if (!(error instanceof SyntaxError) && !error.matches?.(Gio.IOErrorEnum, Gio.IOErrorEnum.NOT_FOUND))
                console.warn(`Linuxtosh: ${error.message}`);
        }
        this._waves.forEach(wave => wave.stop());
        this.duration = Math.min(Math.max(duration, 1), 1000);
        this.amount = Math.min(Math.max(percent || 0, 0), 100) / 100;
    }

    _scan() {
        for (const dock of Main.uiGroup.get_children()) {
            if (dock.name !== DOCK || !dock.dash || this._waves.has(dock))
                continue;
            const wave = new DockWave(dock, this);
            this._waves.set(dock, wave);
            dock.connectObject('destroy', () => {
                wave.abandon();
                this._waves.delete(dock);
            }, this);
        }
    }

    destroy() {
        this._monitor.disconnectObject(this);
        this._monitor.cancel();
        Main.uiGroup.disconnectObject(this);
        Main.overview.disconnectObject(this);
        for (const [dock, wave] of this._waves) {
            dock.disconnectObject(this);
            wave.destroy();
        }
        this._waves.clear();
    }
}
