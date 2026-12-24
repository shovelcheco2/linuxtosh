import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import St from 'gi://St';
import UPower from 'gi://UPowerGlib';

import {PopupAnimation} from 'resource:///org/gnome/shell/ui/boxpointer.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';

import {borrowList, press, sliderRow, syncStyle} from './central.js';
import {blurMenu} from './desfoque.js';

// Entrar num pai novo mostra o ator, mesmo que estivesse escondido.
function move(actor, newParent, next = null) {
    const {visible} = actor;
    actor.get_parent()?.remove_child(actor);
    if (next?.get_parent() === newParent)
        newParent.insert_child_below(actor, next);
    else
        newParent.add_child(actor);
    actor.visible = visible;
}

// Muda atores de pai e sabe devolver cada um ao lugar de onde saiu.
class Loans {
    constructor() {
        this._loans = [];
    }

    take(actor, newParent) {
        const parent = actor.get_parent();
        this._loans.push({actor, parent, next: actor.get_next_sibling()});
        move(actor, newParent);
    }

    returnAll() {
        // De trás para frente, porque o vizinho de um pode ter sido levado depois dele.
        for (const {actor, parent, next} of this._loans.reverse())
            move(actor, parent, next);
        this._loans = [];
    }
}

const SwitchRow = GObject.registerClass(
class SwitchRow extends PopupMenu.PopupSwitchMenuItem {
    _init(title) {
        super._init(title, false, {style_class: 'linuxtosh-chave'});
        this.connect('toggled', (_row, state) => {
            if (this._item && state !== this._item.checked)
                press(this._item);
        });
        this.connect('destroy', () => this.follow(null));
    }

    // Alternar não fecha o menu: a lista logo abaixo mostra o resultado.
    activate() {
        this.toggle();
    }

    follow(item) {
        this._item?.disconnectObject(this);
        this._item = item;
        item?.connectObject('notify::checked', () => this.sync(), 'notify::reactive', () => this.sync(), this);
        this.sync();
    }

    sync() {
        if (!this._item)
            return;
        this.setToggleState(this._item.checked);
        this.setSensitive(this._item.reactive);
    }
});

const StatusButton = GObject.registerClass(
class StatusButton extends PanelMenu.Button {
    _init(title, central) {
        super._init(0, title);
        this._central = central;
        this._wanted = true;
        this.add_style_class_name('linuxtosh-indicador');
        this.box = new St.BoxLayout({style_class: 'panel-status-indicators-box'});
        this.add_child(this.box);

        this.menu.actor.add_style_class_name('linuxtosh-menu');
        this.menu.actor.add_style_class_name('linuxtosh-estado');
        this._slot = new St.BoxLayout({orientation: Clutter.Orientation.VERTICAL, x_expand: true});
        this.menu.connect('open-state-changed', (_menu, open) => {
            if (!open)
                return;
            syncStyle(this.menu.actor);
            this.refresh?.();
            this._borrow();
        });
        this.menu.connect('menu-closed', () => {
            this.release();
            this.visible = this._wanted;
        });
    }

    // Desligar o Foco ou a VPN esconde o ícone; com o menu aberto, isso o fecharia no meio do uso.
    setWanted(wanted) {
        this._wanted = wanted;
        this.visible = wanted || this.menu.isOpen;
    }

    addTitle(text) {
        const row = new PopupMenu.PopupMenuItem(text, {
            reactive: false, can_focus: false, style_class: 'linuxtosh-cabecalho',
        });
        const detail = new St.Label({
            style_class: 'linuxtosh-valor', x_expand: true,
            x_align: Clutter.ActorAlign.END, y_align: Clutter.ActorAlign.CENTER,
        });
        row.add_child(detail);
        this.menu.addMenuItem(row);
        return {row, detail};
    }

    // O item vem de uma função porque a rede principal pode mudar de aparelho.
    addList(source, title) {
        this._source = source;
        this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        if (title)
            this.addTitle(title).row.add_style_class_name('linuxtosh-secao');
        this.menu.box.add_child(this._slot);
    }

    _borrow() {
        const item = this._source?.();
        if (this._list || !item?.menu)
            return;
        const {menu} = item;
        this._central.releaseList(menu);
        // O gerente do item prenderia o clique na lista e a chave acima dela pararia de responder.
        item._menuManager.removeMenu(menu);
        menu._header.hide();
        const giveBack = borrowList(item, this._slot);
        menu.connectObject('open-state-changed', (_menu, open) => {
            if (!open)
                this.menu.close();
        }, this);
        this._list = {item, menu, giveBack};
        menu.open(PopupAnimation.NONE);
    }

    release() {
        if (!this._list)
            return;
        const {item, menu, giveBack} = this._list;
        this._list = null;
        menu.disconnectObject(this);
        giveBack();
        menu._header.show();
        item._menuManager.addMenu(menu);
    }
});

function duration(seconds) {
    const minutes = Math.round(seconds / 60);
    const hours = Math.floor(minutes / 60);
    return [hours && `${hours} h`, minutes % 60 && `${minutes % 60} min`].filter(Boolean).join(' ');
}

function batteryState({State: state, TimeToEmpty: empty, TimeToFull: full}) {
    switch (state) {
    case UPower.DeviceState.CHARGING:
        return full >= 60 ? `Carregando, ${duration(full)} até completar` : 'Carregando';
    case UPower.DeviceState.FULLY_CHARGED:
        return 'Carregada, ligada na tomada';
    case UPower.DeviceState.PENDING_CHARGE:
        return 'Na tomada, sem carregar';
    default:
        return empty >= 60 ? `Na bateria, restam ${duration(empty)}` : 'Na bateria';
    }
}

export class Indicators {
    constructor(uuid, quickSettings, central, glass, icon) {
        this._glass = glass;
        this._uuid = uuid;
        this._settings = quickSettings;
        this._central = central;
        this._buttons = [];
        this._loans = new Loans();

        this._name = quickSettings.accessible_name;
        quickSettings.accessible_name = 'Central de Controle';
        quickSettings.add_style_class_name('linuxtosh-indicador');
        this._icon = new St.Icon({gicon: icon, style_class: 'system-status-icon'});
        quickSettings._indicators.add_child(this._icon);

        if (quickSettings._system)
            this._build();
        else
            this._waitShell();
    }

    // No começo da sessão o Shell ainda está carregando os itens; ele põe todos de uma vez.
    _waitShell() {
        this._settings._indicators.connectObject('child-added', () => {
            this._idle ||= GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE, () => {
                this._idle = 0;
                if (this._settings._system) {
                    this._settings._indicators.disconnectObject(this);
                    this._settings._indicators.set_child_above_sibling(this._icon, null);
                    this._build();
                }
                return GLib.SOURCE_REMOVE;
            });
        }, this);
    }

    _build() {
        const {_network: network, _bluetooth: bluetooth, _doNotDisturb: focus} = this._settings;
        if (network)
            this._addVpn(network);
        if (focus)
            this._addFocus(focus);
        this._addSound('microfone', 'Microfone', this._settings._volumeInput, 'Entrada');
        if (bluetooth)
            this._addToggle('bluetooth', 'Bluetooth', bluetooth, () => bluetooth.quickSettingsItems[0]);
        this._addSound('som', 'Som', this._settings._volumeOutput, 'Saída');
        this._addBattery(this._settings._system);
        if (network) {
            this._addNetwork(network);
            this._addWifi(network._wirelessToggle);
        }
        this.arrange();
    }

    _add(role, title, actor) {
        const button = new StatusButton(title, this._central);
        blurMenu(button.menu, this._glass);
        if (actor) {
            this._loans.take(actor, button.box);
            this._showWith(actor, button);
        }
        this._buttons.push(button);
        Main.panel.addToStatusArea(`${this._uuid}-${role}`, button, 0, 'right');
        return button;
    }

    _showWith(source, button) {
        source.connectObject('notify::visible', () => button.setWanted(source.visible), button);
        button.setWanted(source.visible);
    }

    _addToggle(role, title, actor, source) {
        const button = this._add(role, title, actor);
        const row = new SwitchRow(title);
        row.follow(source());
        button.menu.addMenuItem(row);
        button.addList(source);
        button.refresh = () => row.sync();
        return button;
    }

    _addVpn(network) {
        this._addToggle('vpn', 'VPN', network._vpnIndicator, () => network._vpnToggle);
    }

    _addFocus(focus) {
        const button = this._add('foco', 'Foco', focus);
        const row = new SwitchRow('Não Perturbe');
        row.follow(focus.quickSettingsItems[0]);
        button.menu.addMenuItem(row);
        button.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());
        button.menu.addSettingsAction('Configurações de notificações', 'gnome-notifications-panel.desktop');
    }

    _addSound(role, title, actor, listTitle) {
        if (!actor)
            return;
        const [item] = actor.quickSettingsItems;
        const button = this._add(role, title, actor);
        button.addTitle(title);
        const row = sliderRow(item, title);
        row.add_style_class_name('linuxtosh-volume');
        button.menu.box.add_child(row);
        button.addList(() => item, listTitle);
    }

    _addBattery(system) {
        const {powerToggle} = system._systemItem;
        const button = this._add('bateria', 'Bateria');
        this._loans.take(system, button.box);
        // Sem bateria o GNOME mostra aqui o ícone de desligar, que já está no menu do sistema.
        this._showWith(powerToggle, button);

        const {detail: level} = button.addTitle('Bateria');
        const {row: state} = button.addTitle('');
        state.add_style_class_name('linuxtosh-secao');
        const profiles = this._settings._powerProfiles?.quickSettingsItems[0];
        button.addList(() => profiles?.visible ? profiles : null);
        const settings = button.menu.addSettingsAction('Configurações de energia', 'gnome-power-panel.desktop');
        button.refresh = () => {
            level.text = powerToggle.title ?? '';
            state.label.text = batteryState(powerToggle._proxy);
            settings.visible = !profiles?.visible && Main.sessionMode.allowSettings;
        };
        powerToggle._proxy.connectObject('g-properties-changed', () => button.refresh(), button);
        button.refresh();
    }

    // Só aparece quando a conexão principal não é o Wi-Fi, que tem botão próprio.
    _addNetwork(network) {
        const {_primaryIndicator: icon, _primaryIndicatorBinding: main, _wirelessToggle: wifi} = network;
        const source = () => main.source ?? network._wiredToggle;
        const button = this._add('rede', 'Rede');
        this._loans.take(icon, button.box);
        const row = new SwitchRow('Rede');
        button.menu.addMenuItem(row);
        button.addList(source);
        button.refresh = () => row.sync();
        const sync = () => {
            const item = source();
            const titles = new Map([[network._wiredToggle, 'Rede cabeada'], [network._modemToggle, 'Rede móvel'],
                [network._btToggle, 'Rede por Bluetooth']]);
            button.setWanted(icon.visible && item !== wifi && Boolean(main.source || !wifi.visible));
            button.accessible_name = row.label.text = titles.get(item) ?? 'Rede';
            row.follow(item);
            if (item !== button._list?.item)
                button.release();
        };
        main.connectObject('notify::source', sync, button);
        icon.connectObject('notify::visible', sync, button);
        sync();
    }

    // O ícone do GNOME some com o Wi-Fi desligado; este fica, para dar onde ligar de novo.
    _addWifi(toggle) {
        const button = this._addToggle('wifi', 'Wi-Fi', null, () => toggle);
        const icon = new St.Icon({style_class: 'system-status-icon'});
        toggle.bind_property('icon-name', icon, 'icon-name', GObject.BindingFlags.SYNC_CREATE);
        this._showWith(toggle, button);
        button.box.add_child(icon);
    }

    arrange() {
        const main = this._settings.container;
        const box = main.get_parent();
        for (const {container} of this._buttons) {
            if (container.get_parent() !== box) {
                container.get_parent()?.remove_child(container);
                box.add_child(container);
            }
            container.show();
            box.set_child_below_sibling(container, main);
        }
    }

    destroy() {
        if (this._idle)
            GLib.source_remove(this._idle);
        this._settings._indicators.disconnectObject(this);
        this._buttons.forEach(button => button.release());
        this._loans.returnAll();
        this._buttons.forEach(button => button.destroy());
        this._icon.destroy();
        this._settings.remove_style_class_name('linuxtosh-indicador');
        this._settings.accessible_name = this._name;
    }
}
