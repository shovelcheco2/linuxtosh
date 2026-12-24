import Clutter from 'gi://Clutter';
import St from 'gi://St';

import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {UserWidget} from 'resource:///org/gnome/shell/ui/userWidget.js';

const BRIGHTNESS = 0.85;
// Frações da altura do monitor, medidas em capturas do macOS.
const DATE_TOP = 0.092;
const TIME_SIZE = 0.14;
const TIME_RISE = 0.02;
const NOTIFICATIONS_TOP = 0.29;
const NAME_FROM_BOTTOM = 0.1;
// Do meio do nome até o fim da linha de aviso, abaixo do campo da senha.
const BELOW_NAME = 64;
const MIN_BOTTOM = 12;

export default class LockScreen extends Extension {
    enable() {
        this._undo = [];
        this._dialog = Main.screenShield._dialog;
        if (!this._dialog)
            return;
        this._dialog._stack.opacity = 255;
        // O Shell não chama disable() quando enable() falha, e a tela ficaria pela metade.
        try {
            this._dialog.connectObject('destroy', () => {
                this._dialog = null;
            }, this);
            this._setUp(this._dialog);
        } catch (error) {
            this.disable();
            throw error;
        }
    }

    disable() {
        Main.layoutManager.disconnectObject(this);
        Main.layoutManager.keyboardBox.disconnectObject(this);
        Main.keyboard.disconnectObject(this);
        St.ThemeContext.get_for_stage(global.stage).disconnectObject(this);
        if (this._dialog) {
            this._dialog.disconnectObject(this);
            for (const undo of this._undo.reverse()) {
                try {
                    undo();
                } catch (error) {
                    console.error(error);
                }
            }
            // Ao desbloquear, a tela ainda sobe por um instante e mostraria o visual original.
            if (!Main.sessionMode.isLocked) {
                this._dialog._stack.opacity = 0;
                this._sharpen(this._dialog);
            }
        }
        this._undo = [];
        this._dialog = null;
        this._rest = null;
        this._hint = null;
    }

    _change(actor, properties) {
        const before = Object.fromEntries(Object.keys(properties).map(name => [name, actor[name]]));
        this._undo.push(() => actor.set(before));
        actor.set(properties);
    }

    _sharpen(dialog) {
        for (const widget of dialog._backgroundGroup)
            widget.get_effect('blur')?.set({brightness: BRIGHTNESS, radius: 0});
    }

    _override(name, replacement) {
        const dialog = this._dialog;
        this._undo.push(() => delete dialog[name]);
        dialog[name] = replacement;
    }

    _setUp(dialog) {
        const {_clock: clock, _promptBox: prompt, _notificationsBox: notifications, _stack: stack} = dialog;
        const mainBox = stack.get_parent();
        const {START, CENTER, END, FILL} = Clutter.ActorAlign;

        // Desfeito por último, quando o resto já voltou ao que era.
        this._undo.push(() => {
            dialog._updateBackgroundEffects();
            dialog._setTransitionProgress(dialog._adjustment.value);
        });

        const layout = mainBox.layout_manager;
        this._undo.push(() => (mainBox.layout_manager = layout));
        mainBox.layout_manager = new Clutter.BinLayout();
        this._change(stack, {x_expand: true, y_expand: true, x_align: FILL, y_align: FILL});
        this._change(clock, {style: null, x_align: CENTER, y_align: START});
        this._change(clock._time, {style: null, translation_y: 0});
        this._change(clock._hint, {visible: false});
        this._change(prompt, {style: null, x_align: CENTER, y_align: END});
        this._change(notifications, {style: null, x_expand: true, y_expand: true, x_align: CENTER, y_align: START});
        this._change(dialog._menuButtons, {x_expand: true, y_expand: true});

        this._undo.push(() => clock.set_child_above_sibling(clock._date, clock._time));
        clock.set_child_below_sibling(clock._date, clock._time);

        this._rest = new St.BoxLayout({
            style_class: 'linuxtosh-lock-rest',
            orientation: Clutter.Orientation.VERTICAL,
            x_expand: true, y_expand: true, x_align: CENTER, y_align: END,
        });
        const rest = this._rest;
        this._undo.push(() => rest.destroy());
        this._rest.add_child(new UserWidget(dialog._user, Clutter.Orientation.VERTICAL));
        this._hint = new St.Label({style_class: 'linuxtosh-lock-hint', x_align: CENTER, text: clock._hint.text});
        clock._hint.bind_property('text', this._hint, 'text', 0);
        this._rest.add_child(this._hint);
        mainBox.insert_child_at_index(this._rest, 0);

        this._override('_updateBackgroundEffects', () => this._sharpen(dialog));
        dialog._updateBackgroundEffects();

        const transition = dialog._setTransitionProgress;
        this._override('_setTransitionProgress', progress => {
            transition.call(dialog, progress);
            clock.set({visible: true, opacity: 255, scale_x: 1, scale_y: 1, translation_y: 0});
            prompt.set({scale_x: 1, scale_y: 1, translation_y: 0});
            // O usuário fica por baixo do campo até o fim: os dois mostram a mesma foto no mesmo lugar.
            this._rest.visible = progress < 1;
            this._hint.opacity = 255 * (1 - progress);
        });
        dialog._setTransitionProgress(dialog._adjustment.value);

        const place = () => this._place();
        Main.layoutManager.connectObject('monitors-changed', place, this);
        Main.layoutManager.keyboardBox.connectObject('notify::height', place, this);
        Main.keyboard.connectObject('visibility-changed', place, this);
        St.ThemeContext.get_for_stage(global.stage).connectObject('notify::scale-factor', place, this);
        place();
    }

    _place() {
        const monitor = Main.layoutManager.primaryMonitor;
        if (!this._dialog || !monitor)
            return;
        const {_clock: clock, _promptBox: prompt, _notificationsBox: notifications} = this._dialog;
        const {scaleFactor} = St.ThemeContext.get_for_stage(global.stage);
        const height = monitor.height / scaleFactor;
        // O teclado virtual cobre a parte de baixo, onde fica a senha.
        const keyboard = Main.keyboard.visible ? Main.layoutManager.keyboardBox.height / scaleFactor : 0;
        const bottom = Math.round(keyboard + Math.max(MIN_BOTTOM, height * NAME_FROM_BOTTOM - BELOW_NAME));

        // Pelo estilo, porque o St refaz as margens dos atores a partir dele.
        clock.style = `margin-top: ${Math.round(height * DATE_TOP)}px;`;
        clock._time.style = `font-size: ${Math.round(height * TIME_SIZE)}px;`;
        clock._time.translation_y = -Math.round(monitor.height * TIME_RISE);
        prompt.style = `margin-bottom: ${bottom}px;`;
        this._rest.style = prompt.style;
        notifications.style = `margin-top: ${Math.round(height * NOTIFICATIONS_TOP)}px; ` +
            `margin-bottom: ${bottom + Math.round(height * 0.18)}px;`;
    }
}
