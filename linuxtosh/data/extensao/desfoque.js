import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const RADIUS = 18;
const MARGIN = RADIUS * 2;
const MAX_SHAPES = 32;
const SHAPES = ['linuxtosh-peca', 'linuxtosh-voltar', 'quick-toggle-menu'];
// Quanto do fundo aparece e quanto de claridade se soma a ele, para o texto continuar legível.
const TINTS = {dark: [0.66, 0.10], light: [0.4, 0.56]};

const DECLARATIONS = `
uniform sampler2D tex;
uniform vec2 area;
uniform vec4 shapes[${MAX_SHAPES}];
uniform float radii[${MAX_SHAPES}];
uniform float count;
uniform vec2 tint;
`;
// O Clutter amplia a textura de um efeito: 2 px antes do ator e 1 px depois.
const CODE = `
vec2 point = cogl_tex_coord0_in.xy * (area + 3.0) - 2.0;
float away = 1000.0;
vec2 outward = vec2(0.0);
for (int i = 0; i < ${MAX_SHAPES}; i++) {
    if (float(i) >= count)
        break;
    vec2 middle = shapes[i].zw * 0.5;
    vec2 offset = point - shapes[i].xy - middle;
    vec2 corner = abs(offset) - middle + radii[i];
    float here = length(max(corner, 0.0)) + min(max(corner.x, corner.y), 0.0) - radii[i];
    if (here < away) {
        away = here;
        vec2 direction = max(corner, 0.0);
        if (direction.x + direction.y < 0.001)
            direction = corner.x > corner.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0);
        outward = normalize(direction) * sign(offset);
    }
}
// Perto da borda o vidro é curvo: mostra o que está mais para dentro, como uma lente.
float bend = clamp(1.0 + away / 11.0, 0.0, 1.0);
vec4 behind = texture2D(tex, (point - outward * bend * bend * 16.0 + 2.0) / (area + 3.0));
vec3 color = behind.rgb / max(behind.a, 0.004);
float grey = dot(color, vec3(0.299, 0.587, 0.114));
color = clamp(mix(vec3(grey), color, 1.15), 0.0, 1.0) * tint.x + tint.y;
float line = smoothstep(-1.7, -0.7, away);
color = mix(color, vec3(1.0), line * mix(0.10, 0.62, outward.y * outward.y));
color += 0.05 * bend * bend;
float inside = clamp(0.5 - away, 0.0, 1.0);
float outline = 0.28 * clamp(1.5 - away, 0.0, 1.0) * (1.0 - inside);
cogl_color_out = vec4(min(color, 1.0) * inside, inside + outline) * cogl_color_in.a;
`;

const Shapes = GObject.registerClass(
class LinuxtoshShapes extends Shell.GLSLEffect {
    vfunc_build_pipeline() {
        this.add_glsl_snippet(Cogl.SnippetHook.FRAGMENT, DECLARATIONS, CODE, false);
    }

    update(size, shapes, radii, tint) {
        const key = JSON.stringify([size, shapes, radii, tint]);
        if (key === this._key)
            return;
        this._key = key;
        const fill = (list, length) => [...list, ...new Array(length - list.length).fill(0)];
        for (const [name, components, values] of [
            ['area', 2, size],
            ['shapes', 4, fill(shapes.flat(), MAX_SHAPES * 4)],
            ['radii', 1, fill(radii, MAX_SHAPES)],
            ['count', 1, [radii.length]],
            ['tint', 2, tint],
        ])
            this.set_uniform_float(this.get_uniform_location(name), components, values);
        this.queue_repaint();
    }
});

// O desfoque do Shell só faz retângulos; aqui ele é recortado no contorno das peças que estão por cima.
export const Backdrop = GObject.registerClass(
class LinuxtoshBackdrop extends St.Widget {
    _init(pieces) {
        super._init({width: 0, height: 0, x_expand: true, y_expand: true, visible: false});
        this._pieces = pieces;
        this._shapes = new Shapes();
        this.add_effect(this._shapes);
        this._blurred = new Clutter.Actor({clip_to_allocation: true});
        this._blurred.add_effect(new Shell.BlurEffect({mode: Shell.BlurMode.ACTOR, radius: RADIUS, brightness: 1}));
        this._copy = new Clutter.Actor();
        this._clones = new Map();
        this._blurred.add_child(this._copy);
        this.add_child(this._blurred);
        this.clip_to_allocation = true;
        this.connect('destroy', () => this.stop());
    }

    vfunc_allocate(box) {
        this.set_allocation(box);
        const [width, height] = box.get_size();
        this._blurred.allocate(new Clutter.ActorBox({x1: -MARGIN, y1: -MARGIN, x2: width + MARGIN, y2: height + MARGIN}));
    }

    start() {
        if (this._paintId)
            return;
        this._paintId = global.stage.connect('before-paint', () => this._follow());
        this.show();
        this._follow();
    }

    stop() {
        if (!this._paintId)
            return;
        global.stage.disconnect(this._paintId);
        this._paintId = 0;
        this._copy.destroy_all_children();
        this._clones.clear();
        this.hide();
    }

    // O grupo de janelas tem tamanho zero e não serve de fonte para uma cópia só.
    _copyScene() {
        const sources = global.window_group.get_children()
            .flatMap(actor => actor === Main.layoutManager._backgroundGroup ? actor.get_children() : [actor])
            .filter(actor => actor.visible && actor.width > 0);
        for (const [source, clone] of this._clones) {
            if (!sources.includes(source)) {
                clone.destroy();
                this._clones.delete(source);
            }
        }
        sources.forEach((source, index) => {
            let clone = this._clones.get(source);
            if (!clone) {
                clone = new Clutter.Clone({source});
                this._clones.set(source, clone);
                this._copy.add_child(clone);
            }
            if (this._copy.get_child_at_index(index) !== clone)
                this._copy.set_child_at_index(clone, index);
            if (clone.x !== source.x || clone.y !== source.y)
                clone.set_position(source.x, source.y);
        });
    }

    _follow() {
        if (!this.has_allocation() || !this._pieces.has_allocation())
            return;
        const [x, y] = this.get_transformed_position();
        const [width, height] = [this.width, this.height].map(Math.round);
        if (!width || !height || Number.isNaN(x))
            return;
        const move = {translation_x: MARGIN - Math.round(x), translation_y: MARGIN - Math.round(y)};
        if (this._copy.translation_x !== move.translation_x || this._copy.translation_y !== move.translation_y)
            this._copy.set(move);
        this._copyScene();

        const shapes = [];
        const radii = [];
        const visit = actor => {
            if (!actor.mapped || shapes.length === MAX_SHAPES)
                return;
            if (SHAPES.some(name => actor.has_style_class_name?.(name))) {
                const [left, top] = actor.get_transformed_position();
                const [w, h] = actor.get_transformed_size();
                shapes.push([left - x, top - y, w, h].map(Math.round));
                radii.push(Math.min(actor.get_theme_node().get_border_radius(St.Corner.TOPLEFT), w / 2, h / 2));
                return;
            }
            actor.get_children().forEach(visit);
        };
        visit(this._pieces);
        this._shapes.update([width, height], shapes, radii, TINTS[Main.getStyleVariant()] ?? TINTS.dark);
    }
});
