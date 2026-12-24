import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {PopupAnimation} from 'resource:///org/gnome/shell/ui/boxpointer.js';
import {Slider} from 'resource:///org/gnome/shell/ui/slider.js';

import {Backdrop} from './desfoque.js';

const PINNED_SLOTS = 6;
const HIDE_OTHERS = 'linuxtosh-ocultar-outros';
const CALCULATORS = ['org.gnome.Calculator.desktop', 'gnome-calculator_gnome-calculator.desktop'];

export function syncStyle(actor) {
    if (Main.getStyleVariant() === 'light')
        actor.add_style_class_name('linuxtosh-claro');
    else
        actor.remove_style_class_name('linuxtosh-claro');
}

export function press(item) {
    if (item.toggleMode)
        item.checked = !item.checked;
    item.emit('clicked', 1);
}

// Cada item tem uma lista só, que a Central e os botões da barra pegam emprestada enquanto a mostram.
export function borrowList({menu}, newParent) {
    const {actor} = menu;
    const owner = actor.get_parent();
    const next = actor.get_next_sibling();
    const [constraint] = actor.get_constraints();
    constraint.enabled = false;
    owner.remove_child(actor);
    newParent.add_child(actor);
    return () => {
        if (menu.isOpen)
            menu.close(PopupAnimation.NONE);
        newParent.remove_child(actor);
        // Fora da tela a animação de fechar para no meio e não esconde a lista.
        for (const part of [actor, menu.box])
            part.remove_all_transitions();
        if (next?.get_parent() === owner)
            owner.insert_child_below(actor, next);
        else
            owner.add_child(actor);
        actor.set({visible: false, height: 0});
        constraint.enabled = true;
    };
}

export function sliderRow(item, title) {
    const row = new St.BoxLayout({
        style_class: 'linuxtosh-regua-linha', y_expand: true, y_align: Clutter.ActorAlign.START,
    });
    const icon = new St.Button({
        style_class: 'linuxtosh-simbolo', child: new St.Icon(), accessible_name: item.iconLabel || title,
    });
    item.bind_property('icon-name', icon.child, 'icon-name', GObject.BindingFlags.SYNC_CREATE);
    for (const property of ['reactive', 'can-focus'])
        item.bind_property('icon-reactive', icon, property, GObject.BindingFlags.SYNC_CREATE);
    icon.connect('clicked', () => item.emit('icon-clicked'));
    row.add_child(icon);

    const slider = new Slider(0);
    slider.accessible_name = title;
    slider.set({x_expand: true, y_align: Clutter.ActorAlign.CENTER});
    for (const property of ['maximum-value', 'overdrive-start'])
        item.slider.bind_property(property, slider, property, GObject.BindingFlags.SYNC_CREATE);
    item.slider.bind_property('value', slider, 'value',
        GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.BIDIRECTIONAL);
    for (const signal of ['drag-begin', 'drag-end'])
        slider.connect(signal, () => item.slider.emit(signal));
    row.add_child(slider);
    return row;
}

function stack(vertical, ...children) {
    const box = new St.BoxLayout({
        style_class: 'linuxtosh-pilha',
        orientation: vertical ? Clutter.Orientation.VERTICAL : Clutter.Orientation.HORIZONTAL,
    });
    children.filter(Boolean).forEach(child => box.add_child(child));
    return box;
}

const Circle = GObject.registerClass(
class Circle extends St.Button {
    _init(name, icon, params) {
        super._init({
            style_class: 'linuxtosh-circulo',
            can_focus: true,
            accessible_name: name,
            button_mask: St.ButtonMask.ONE | St.ButtonMask.THREE,
            y_align: Clutter.ActorAlign.CENTER,
            child: new St.Icon(icon ? {icon_name: icon} : {}),
            ...params,
        });
    }

    follow(item) {
        const sync = () => {
            this.child.gicon = item.gicon ?? (item.iconName ? Gio.ThemedIcon.new(item.iconName) : null);
        };
        item.connectObject('notify::gicon', sync, 'notify::icon-name', sync, this);
        sync();
        for (const [from, to] of [['checked', 'checked'], ['reactive', 'reactive'], ['title', 'accessible-name']])
            item.bind_property(from, this, to, GObject.BindingFlags.SYNC_CREATE);
    }
});

// Os botões do painel original continuam existindo, escondidos; estas peças só os mostram e acionam.
export class Central {
    constructor(quickSettings, mediaSource, dir, glass) {
        this._dir = dir;
        this._glass = glass;
        this._settings = quickSettings;
        this._media = mediaSource;
        this._menu = quickSettings.menu;
        this._menu.actor.add_style_class_name('linuxtosh-controle');
        this._menu._grid.hide();
        // A posição desta camada é calculada pela grade; com ela escondida, a conta dá um valor inválido.
        this._menu._overlay.hide();
        // O painel escureceria junto com a lista de redes, que agora abre dentro dele.
        this._menu._setDimmed = () => {};

        this._box = new St.BoxLayout({
            style_class: 'linuxtosh-central',
            orientation: Clutter.Orientation.VERTICAL,
        });
        this._backdrop = new Backdrop(this._box);
        this._layers = new St.Widget({layout_manager: new Clutter.BinLayout()});
        this._layers.add_child(this._backdrop);
        this._layers.add_child(this._box);
        this._menu.box.add_child(this._layers);
        this._openId = this._menu.connect('open-state-changed', (_menu, open) => {
            if (open)
                this._show('central');
            this._syncBackdrop();
        });
        // Fechando, o menu ainda aparece até o fim da animação.
        this._closedId = this._menu.actor.connect('notify::mapped', () => this._syncBackdrop());
        St.Settings.get().connectObject('notify::color-scheme', () => syncStyle(this._box), this);
        this._show('central');
    }

    _syncBackdrop() {
        const blurred = this._menu.actor.mapped && this._glass.blurs;
        if (blurred) {
            this._box.add_style_class_name('linuxtosh-desfocada');
            this._backdrop.start();
        } else {
            this._box.remove_style_class_name('linuxtosh-desfocada');
            this._backdrop.stop();
        }
    }

    _show(page) {
        this._returnDetail();
        this._page = page;
        this._watched?.forEach(item => item.disconnectObject(this));
        this._media.disconnectObject(this);
        this._box.destroy_all_children();
        syncStyle(this._box);

        this._watched = this._menu._grid.get_children().filter(item => 'title' in item || item.slider);
        this._watched.forEach(item => item.connectObject('notify::visible', () => this._queueShow(), this));
        this._content = page === 'central' ? this._buildMain() : this._buildOthers();
        this._box.add_child(this._content);
    }

    _queueShow() {
        if (!this._menu.isOpen || this._idle)
            return;
        this._idle = GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
            this._idle = 0;
            // Com uma lista aberta, a volta dela já refaz a página.
            if (this._menu.isOpen && !this._detail)
                this._show(this._page);
            return GLib.SOURCE_REMOVE;
        });
    }

    _choose() {
        const settings = this._settings;
        const first = name => settings[name]?.quickSettingsItems[0];
        const {_wirelessToggle: wifi, _wiredToggle: wired} = settings._network ?? {};
        const shown = item => item?.visible;
        const network = [wifi, wired].find(shown);
        const focus = first('_doNotDisturb');
        const dark = first('_darkMode');
        const toggles = this._watched.filter(item => item.visible && 'title' in item);
        const bluetooth = [first('_bluetooth')].find(shown);
        const preferred = ['_nightLight', '_powerProfiles', '_rfkill'].map(first).filter(shown);
        const rest = toggles.filter(item => ![network, bluetooth, focus, dark, ...preferred].includes(item));
        const pool = [...preferred, ...rest];
        // Ao lado da música cabem duas cápsulas; na falta de uma, dois botões redondos.
        const slots = 2 + (network ? 0 : 2) + (bluetooth ? 0 : 2);
        const small = [...pool.slice(0, slots), ...preferred.slice(slots)];
        return {network, bluetooth, focus, dark, small, others: pool.filter(item => !small.includes(item))};
    }

    _buildMain() {
        const {network, bluetooth, focus, dark, small, others} = this._choose();
        const circles = small.map(item => this._smallTile(item));
        const grid = stack(true);

        const left = stack(true, ...[network, bluetooth].map(
            item => item ? this._wideTile(item) : stack(false, ...circles.splice(0, 2))));
        grid.add_child(stack(false, left, this._musicTile()));
        grid.add_child(stack(false, focus && this._wideTile(focus, 'Foco'), ...circles.splice(0, 2)));

        const calculator = CALCULATORS.map(id => Shell.AppSystem.get_default().lookup_app(id)).find(Boolean);
        circles.push(...[
            dark && this._smallTile(dark),
            calculator && this._actionTile('Calculadora', 'accessories-calculator-symbolic', () => calculator.activate()),
            this._actionTile('Capturar a tela', 'camera-photo-symbolic', () => Main.screenshotUI.open()),
        ].filter(Boolean));
        while (circles.length > 0)
            grid.add_child(stack(false, ...circles.splice(0, 4)));

        for (const [name, title, loudest] of [
            ['_brightness', 'Tela', 'display-brightness-symbolic'],
            ['_volumeOutput', 'Som', 'audio-volume-high-symbolic'],
            ['_volumeInput', 'Microfone', null],
        ]) {
            const item = this._settings[name]?.quickSettingsItems[0];
            if (item?.visible)
                grid.add_child(this._sliderTile(item, title, loudest));
        }

        if (!this._hidesOthers()) {
            const pinned = others.slice(0, PINNED_SLOTS);
            for (let i = 0; i < pinned.length; i += 2)
                grid.add_child(stack(false, ...pinned.slice(i, i + 2).map(item => this._wideTile(item))));
        }

        if (others.length > 0 || this._extraSliders().length > 0) {
            const more = new St.Button({
                style_class: 'linuxtosh-voltar linuxtosh-mais', can_focus: true, label: 'Outros controles',
                x_align: Clutter.ActorAlign.CENTER,
            });
            more.connect('clicked', () => this._show('outros'));
            grid.add_child(more);
        }
        return grid;
    }

    _hidesOthers() {
        return global.get_persistent_state('b', HIDE_OTHERS)?.unpack() ?? false;
    }

    _extraSliders() {
        const own = ['_brightness', '_volumeOutput', '_volumeInput']
            .map(name => this._settings[name]?.quickSettingsItems[0]);
        return this._watched.filter(item => item.slider && item.visible && !own.includes(item));
    }

    _buildOthers() {
        const list = stack(true);
        list.add_child(this._backButton(() => this._show('central')));
        for (const item of this._choose().others)
            list.add_child(this._wideTile(item));
        for (const item of this._extraSliders())
            list.add_child(this._sliderTile(item, item.accessible_name ?? ''));
        const hidden = this._hidesOthers();
        const pin = new St.Button({
            style_class: 'linuxtosh-voltar', can_focus: true, x_align: Clutter.ActorAlign.START,
            label: hidden ? 'Mostrar na Central' : 'Ocultar da Central',
        });
        pin.connect('clicked', () => {
            global.set_persistent_state(HIDE_OTHERS, new GLib.Variant('b', !hidden));
            this._show('central');
        });
        list.add_child(pin);
        return list;
    }

    _backButton(callback) {
        const box = new St.BoxLayout({style_class: 'linuxtosh-voltar-caixa'});
        box.add_child(new St.Icon({icon_name: 'go-previous-symbolic'}));
        box.add_child(new St.Label({text: 'Central de Controle', y_align: Clutter.ActorAlign.CENTER}));
        const button = new St.Button({
            style_class: 'linuxtosh-voltar', can_focus: true, child: box,
            accessible_name: 'Voltar à Central de Controle', x_align: Clutter.ActorAlign.START,
        });
        button.connect('clicked', callback);
        return button;
    }

    _wideTile(item, title = null) {
        const tile = new St.BoxLayout({style_class: 'linuxtosh-peca linuxtosh-larga'});
        const circle = new Circle('', null, {});
        circle.follow(item);
        circle.connect('clicked', () => press(item));
        tile.add_child(circle);

        const labels = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL, y_align: Clutter.ActorAlign.CENTER,
            x_expand: true, x_align: Clutter.ActorAlign.START,
        });
        const name = new St.Label({style_class: 'linuxtosh-titulo', text: title ?? ''});
        const detail = new St.Label({style_class: 'linuxtosh-detalhe'});
        labels.add_child(name);
        labels.add_child(detail);
        const sync = () => {
            if (!title)
                name.text = item.title ?? '';
            detail.text = item.subtitle || (item.checked ? 'Ligado' : 'Desligado');
        };
        item.connectObject('notify::title', sync, 'notify::subtitle', sync, 'notify::checked', sync, tile);
        sync();

        const text = new St.Button({
            style_class: 'linuxtosh-texto', can_focus: true, x_expand: true, child: labels,
            label_actor: name,
        });
        text.connect('clicked', () => this._hasMenu(item) ? this._openDetail(item) : press(item));
        tile.add_child(text);
        return tile;
    }

    _smallTile(item) {
        const tile = new Circle('', null, {style_class: 'linuxtosh-peca linuxtosh-redonda'});
        tile.follow(item);
        // Os modos de energia são três; alternar às cegas não diria qual ficou.
        const isChoice = this._settings._powerProfiles?.quickSettingsItems.includes(item);
        tile.connect('clicked', (_tile, button) => {
            if (this._hasMenu(item) && (isChoice || button === Clutter.BUTTON_SECONDARY))
                this._openDetail(item);
            else
                press(item);
        });
        tile.connect('popup-menu', () => this._hasMenu(item) && this._openDetail(item));
        return tile;
    }

    _tileButton(name, icon, callback) {
        const tile = new Circle(name, icon, {style_class: 'linuxtosh-peca linuxtosh-redonda'});
        tile.connect('clicked', callback);
        return tile;
    }

    _actionTile(name, icon, callback) {
        return this._tileButton(name, icon, () => {
            this._menu.close(PopupAnimation.NONE);
            callback();
        });
    }

    _sliderTile(item, title, loudest = null) {
        const tile = new St.BoxLayout({
            style_class: 'linuxtosh-peca linuxtosh-regua', orientation: Clutter.Orientation.VERTICAL, x_expand: true,
        });
        const header = new St.BoxLayout({y_expand: true, y_align: Clutter.ActorAlign.END});
        header.add_child(new St.Label({
            style_class: 'linuxtosh-titulo', text: title, x_expand: true, y_align: Clutter.ActorAlign.CENTER,
        }));
        tile.add_child(header);
        const row = sliderRow(item, title);
        if (loudest) {
            row.add_child(new St.Icon({
                style_class: 'linuxtosh-ponta', icon_name: loudest, y_align: Clutter.ActorAlign.CENTER,
            }));
        }
        tile.add_child(row);

        if (this._hasMenu(item)) {
            const more = new St.Button({
                style_class: 'linuxtosh-simbolo', can_focus: true, accessible_name: `Opções de ${title}`,
                child: new St.Icon({icon_name: 'go-next-symbolic'}),
            });
            more.connect('clicked', () => this._openDetail(item));
            header.add_child(more);
        }
        return tile;
    }

    _symbol(name) {
        return new Gio.FileIcon({file: this._dir.get_child(`${name}-symbolic.svg`)});
    }

    _musicTile() {
        const tile = new St.BoxLayout({
            style_class: 'linuxtosh-peca linuxtosh-musica', orientation: Clutter.Orientation.VERTICAL,
        });
        const cover = new St.Icon({style_class: 'linuxtosh-capa', x_align: Clutter.ActorAlign.START});
        const title = new St.Label({style_class: 'linuxtosh-titulo'});
        const artist = new St.Label({style_class: 'linuxtosh-detalhe'});
        const open = new St.Button({x_expand: true, y_expand: true, can_focus: true, label_actor: title});
        open.child = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true});
        for (const child of [cover, title, artist])
            open.child.add_child(child);
        tile.add_child(open);

        const controls = new St.BoxLayout({style_class: 'linuxtosh-tocador', x_align: Clutter.ActorAlign.CENTER});
        tile.add_child(controls);
        let player = null;
        const button = (name, icon, callback) => {
            const actor = new St.Button({
                style_class: 'linuxtosh-simbolo', can_focus: true, accessible_name: name,
                child: new St.Icon({gicon: this._symbol(icon)}),
            });
            actor.connect('clicked', () => player && callback(player));
            controls.add_child(actor);
            return actor;
        };
        const previous = button('Anterior', 'voltar', p => p.previous());
        const play = button('Tocar ou pausar', 'tocar', p => p.playPause());
        const next = button('Próxima', 'avancar', p => p.next());
        open.connect('clicked', () => {
            if (!player)
                return;
            this._menu.close();
            player.raise();
        });

        const sync = () => {
            const {players} = this._media;
            const chosen = players.find(p => p.status === 'Playing') ?? players[0] ?? null;
            if (chosen !== player) {
                player?.disconnectObject(tile);
                player = chosen;
            }
            for (const other of players) {
                other.disconnectObject(tile);
                other.connectObject('changed', sync, tile);
            }
            title.text = player?.trackTitle || 'Nada tocando';
            artist.text = player?.trackArtists?.join(', ') ?? '';
            artist.visible = artist.text !== '';
            const url = player?.trackCoverUrl;
            cover.gicon = url
                ? new Gio.FileIcon({file: Gio.File.new_for_uri(url)})
                : player?.app?.get_icon() ?? Gio.ThemedIcon.new('audio-x-generic-symbolic');
            cover[player ? 'remove_style_class_name' : 'add_style_class_name']('linuxtosh-sem-capa');
            play.child.gicon = this._symbol(player?.status === 'Playing' ? 'pausar' : 'tocar');
            for (const [actor, enabled] of [[previous, player?.canGoPrevious], [play, player], [next, player?.canGoNext]]) {
                actor.reactive = Boolean(enabled);
                actor.opacity = enabled ? 255 : 140;
            }
        };
        this._media.connectObject('player-added', sync, 'player-removed', sync, this);
        sync();
        return tile;
    }

    _hasMenu(item) {
        return Boolean(item.menu && (item.menuEnabled ?? true));
    }

    _openDetail(item) {
        const {menu} = item;
        // Um botão da barra ainda pode estar fechando com esta lista.
        if (this._detail || menu.actor.get_parent() !== this._menu._overlay)
            return;
        this._content.hide();
        // Tocar fora da lista a fecha, então o botão não precisa de ação própria.
        const back = this._backButton(() => {});
        this._box.add_child(back);
        const giveBack = borrowList(item, this._box);
        const closedId = menu.connect('menu-closed', () => this._show(this._page));
        this._detail = {menu, giveBack, back, closedId};
        menu.open();
    }

    releaseList(menu) {
        if (this._detail?.menu === menu)
            this._show('central');
    }

    _returnDetail() {
        if (!this._detail)
            return;
        const {menu, giveBack, back, closedId} = this._detail;
        this._detail = null;
        menu.disconnect(closedId);
        giveBack();
        back.destroy();
    }

    destroy() {
        if (this._idle)
            GLib.source_remove(this._idle);
        this._menu.close(PopupAnimation.NONE);
        this._returnDetail();
        this._menu.disconnect(this._openId);
        this._menu.actor.disconnect(this._closedId);
        St.Settings.get().disconnectObject(this);
        this._media.disconnectObject(this);
        this._watched.forEach(item => item.disconnectObject(this));
        this._layers.destroy();
        delete this._menu._setDimmed;
        this._menu._grid.show();
        for (const constraint of this._menu._overlay.get_constraints()) {
            if (Number.isNaN(constraint.offset))
                constraint.offset = 0;
        }
        this._menu._overlay.show();
        this._menu.actor.remove_style_class_name('linuxtosh-controle');
    }
}

export class Agenda {
    constructor(dateMenu) {
        this._dateMenu = dateMenu;
        this._messages = dateMenu._messageList;
        this._area = this._messages.get_parent();
        this._area.orientation = Clutter.Orientation.VERTICAL;
        dateMenu.menu.actor.add_style_class_name('linuxtosh-agenda');
        dateMenu._date.hide();
        this._clocks = dateMenu._clocksItem;
        const sync = () => {
            this._messages.visible = !this._messages._messageView.empty;
        };
        this._messages._messageView.connectObject('notify::empty', sync, this);
        this._openId = dateMenu.menu.connect('open-state-changed', (_menu, open) => {
            if (!open)
                return;
            syncStyle(dateMenu.menu.actor);
            sync();
            // Sem relógios, a seção é só um convite para abrir o app Relógios.
            if (this._clocks.visible && this._clocks._locations.length === 0) {
                this._clocks.hide();
                this._hidClocks = true;
            }
        });
        sync();
    }

    destroy() {
        const {menu} = this._dateMenu;
        menu.close(PopupAnimation.NONE);
        menu.disconnect(this._openId);
        this._messages._messageView.disconnectObject(this);
        this._messages.show();
        this._dateMenu._date.show();
        if (this._hidClocks)
            this._clocks.show();
        this._area.orientation = Clutter.Orientation.HORIZONTAL;
        menu.actor.remove_style_class_name('linuxtosh-agenda');
        menu.actor.remove_style_class_name('linuxtosh-claro');
    }
}
