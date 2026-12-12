import json
import re

from ai.modules.localize import html_literals as hl
from ai.modules.localize import inject as inj
from ai.modules.localize import python_literals as pl
from ai.modules.localize.engine import LocalizeEngine
from ai.modules.localize.extract import Item
from ai.modules.localize.profile import LocaleProfile
from ai.services.lang_format import parse_lang

TEMPLATE = """<!-- A comment with Text that is not shown -->
<div class="status" [class.busy]="busy">
    @if (busy && mode === 'fast') {
    Processing your request<br>
    <span class="blink">Hello {{ user.name }}, {{ count() }} left</span>
    } @else {
    Ready &amp; waiting
    }
    <button (click)="save('Not this')" title="Save the file" aria-label="Save">{{ busy ? 'Saving' : 'Save' }}</button>
    <input placeholder="Type here..." [title]="'Bound title'" [class.x]="'not text'">
    <span>{{ s.date | date:'MMM d' }} ago</span>
    <i>&nbsp;</i> J.A.R.V.I.S.
    @for (x of items; track x) { <li>{{ x }}</li> } @empty { Nothing yet }
    <style>.a { content: "No style text"; }</style>
    {{ t('done.key') }} {{ ok ? 'OK' : 'online' }}
</div>
"""


def _texts(literals):
    return [pl.render(lit, {})[0] for lit in literals]


def test_template_texts_attributes_and_expression_strings():
    literals = hl.index(TEMPLATE, ["t"])
    texts = _texts(literals)
    assert texts[:3] == ["Processing your request", "Hello {name}, {count} left", "Ready & waiting"]
    for wanted in ("Save the file", "Save", "Saving", "Type here...", "Bound title", "{date} ago",
                   "Nothing yet", "J.A.R.V.I.S.", "OK", "online"):
        assert wanted in texts, wanted
    for unwanted in ("Not this", "not text", "No style text", "fast", "done.key"):
        assert not any(unwanted in t for t in texts), unwanted
    assert not any("comment" in t.lower() for t in texts)
    hello = next(lit for lit in literals if lit.template.startswith("Hello"))
    assert hello.exprs == ["user.name", "count()"] and hello.wrap == "{{ {lookup} }}" and hello.markup
    assert TEMPLATE[hello.start:hello.start + len(hello.source)] == hello.source
    date = next(lit for lit in literals if "ago" in lit.template)
    assert date.exprs == ["(s.date | date:'MMM d')"]
    attr = next(lit for lit in literals if lit.template == "Save" and lit.markup)
    assert attr.source == 'aria-label="Save"' and attr.wrap == '[attr.aria-label]="{lookup}"'
    picked = _texts(pl.candidates(literals))
    assert "OK" in picked and "online" not in picked and "Saving" in picked


def test_concatenations_and_pipe_arguments():
    from ai.modules.localize import clike_literals as cl
    ts = "a = 'Free ' + m.host + '\\'s memory';\nb = x ? 'Paired as ' + d!.name : 'No';\ni += 1;\n"
    literals = cl.index(ts, "ts")
    assert [pl.render(lit, {}) for lit in literals] == [
        ("Free {host}'s memory", {"host": "m.host"}), ("Paired as {name}", {"name": "d!.name"}), ("No", {})]
    assert literals[0].source == "'Free ' + m.host + '\\'s memory'"
    page = "<i>{{ s.d | date:'MMM d, HH:mm' }}</i><b>{{ a ? 'Hello there' : b || 'Fallback text' }}</b>"
    assert _texts(hl.index(page)) == ["Hello there", "Fallback text"]


def _profile(tmp_path, **extra):
    data = {
        "src": "src", "ext": ["ts", "html"], "exclude": ["*.spec.ts"], "catalog": {
            "dir": "public/locales",
            "namespace_rules": [["^components/", ""], ["\\.component$", ""], ["([^/]+)/\\1$", "\\1"], ["-", "_"]]},
        "accessor": {"plain": "t('{key}')", "with_args": "t('{key}', { {args} })", "arg": "{name}: {expr}"},
        "helper": {"detect": "= scoped(", "import": "import { scoped } from '{rel:src/i18n/i18n}';",
                   "code": "const t = scoped('{namespace}');"},
        "templates": {"ext": ["html"], "member": "protected readonly t = t;"},
    }
    data.update(extra)
    (tmp_path / ".agents").mkdir(exist_ok=True)
    (tmp_path / ".agents" / "locale.json").write_text(json.dumps(data), encoding="utf-8")
    return LocaleProfile.load(str(tmp_path))


def test_profile_namespace_rules_companion_and_relative_import(tmp_path):
    profile = _profile(tmp_path)
    rel = "components/chat/empty-state/empty-state.component.html"
    assert profile.namespace(rel) == "chat.empty_state"
    assert profile.namespace(profile.companion(rel)) == "chat.empty_state"
    assert profile.companion(rel) == "components/chat/empty-state/empty-state.component.ts"
    assert profile.namespace("app/app.ts") == "app"
    assert profile.import_for("components/chat/x.ts") == "import { scoped } from '../../i18n/i18n';"
    assert profile.import_for("main.ts") == "import { scoped } from './i18n/i18n';"


def test_template_lookups_replace_by_position(tmp_path):
    profile = _profile(tmp_path)
    code = '<p title="Save">Save</p>\n<b>Hello {{ user.name }}</b>\n<i>{{ a ? \'Save\' : \'Ready now\' }}</i>\n'
    items = [Item(key="label.save", text="Save", source="Save", wrap="{{ {lookup} }}"),
             Item(key="label.save_title", text="Save", source='title="Save"', wrap='[title]="{lookup}"'),
             Item(key="status.hello", text="Hello {name}", source="Hello {{ user.name }}",
                  placeholders={"name": "user.name"}, wrap="{{ {lookup} }}"),
             Item(key="status.ready", text="Ready now", source="'Ready now'")]
    result = inj.deterministic(profile, code, items, ext="html")
    assert result.code == ('<p [title]="t(\'label.save_title\')">{{ t(\'label.save\') }}</p>\n'
                           "<b>{{ t('status.hello', { name: user.name }) }}</b>\n"
                           "<i>{{ a ? 'Save' : t('status.ready') }}</i>\n")
    assert not result.leftovers


def test_repeated_template_texts_share_a_key(tmp_path):
    from ai.modules.localize.extract import add_repeats
    profile = _profile(tmp_path)
    code = '<button title="Rename session" aria-label="Rename session">Rename session</button>\n'
    candidates = pl.candidates(hl.index(code))
    picked = {"label.rename": Item(key="label.rename", text="Rename session", source='aria-label="Rename session"',
                                   wrap='[attr.aria-label]="{lookup}"')}
    assert add_repeats(picked, candidates) == 2
    result = inj.deterministic(profile, code, list(picked.values()), ext="html")
    assert result.code == ('<button [title]="t(\'label.rename\')" [attr.aria-label]="t(\'label.rename\')">'
                           "{{ t('label.rename') }}</button>\n")


def test_module_level_constants_and_ts_data_uses(tmp_path):
    profile = _profile(tmp_path)
    code = ("const LABELS = ['Open the file now', 'Close'];\nexport const make = () => 'Lazy text here';\n"
            "class A { x = 'Field text here'; }\n")
    items = [Item(key="a.open", text="Open the file now", source="'Open the file now'"),
             Item(key="a.lazy", text="Lazy text here", source="'Lazy text here'"),
             Item(key="a.field", text="Field text here", source="'Field text here'")]
    assert [i.key for i in inj.module_level_items(code, items)] == ["a.open"]
    uses = inj.data_uses_clike(profile, "if (m === t('a.b')) {}\nlocalStorage.getItem(t('c.d'));\n"
                                        "if (t('e.f') === t('g.h')) {}\n")
    assert uses == [("a.b", "the code compares it"), ("c.d", "used as a key, a selector or a URL")]


class _PickAll:
    def __call__(self, messages, system=None, **kwargs):
        body = messages[-1]["content"].split("CANDIDATES:", 1)[-1]
        source = next(m["content"] for m in messages if m["content"].startswith("Source file"))
        name = re.search(r"Source file \S*?([\w-]+)\.component\.(\w+)", source)
        prefix = f"{name.group(2)}.s" if name else "s.s"
        return "\n\n".join(f"@[{prefix}{n}]\n{n}" for n in re.findall(r"^@\[(\d+)\]", body, re.M))


def test_template_and_code_end_to_end(tmp_path):
    folder = tmp_path / "src" / "components" / "chat" / "empty-state"
    folder.mkdir(parents=True)
    (tmp_path / "src" / "i18n").mkdir()
    (tmp_path / "src" / "i18n" / "i18n.ts").write_text("export function scoped() {}\n", encoding="utf-8")
    ts = folder / "empty-state.component.ts"
    page = folder / "empty-state.component.html"
    ts.write_text("import { Component } from '@angular/core';\n\n@Component({\n  selector: 'app-empty',\n"
                  "  templateUrl: './empty-state.component.html',\n})\nexport class EmptyStateComponent {\n"
                  "  label(): string {\n    return 'Untitled chat';\n  }\n}\n", encoding="utf-8")
    page.write_text("<p>Awaiting command</p>\n<span title=\"Try this\">{{ label() }}</span>\n", encoding="utf-8")
    profile = _profile(tmp_path, exclude=["i18n/*"])
    engine = LocalizeEngine(profile, llm_call=_PickAll())
    engine.run("extract")
    catalog = tmp_path / "public" / "locales" / "en-EN" / "chat" / "empty_state.lang"
    text = catalog.read_text(encoding="utf-8")
    assert "Awaiting command" in text and "Try this" in text and "Untitled chat" in text
    engine.run("inject")
    html_code, ts_code = page.read_text(encoding="utf-8"), ts.read_text(encoding="utf-8")
    assert "<p>{{ t('html.s1') }}</p>" in html_code and "[title]=\"t('html.s2')\"" in html_code
    assert "import { scoped } from '../../../i18n/i18n';" in ts_code
    assert "const t = scoped('chat.empty_state');" in ts_code
    assert "  protected readonly t = t;\n" in ts_code and "return t('ts.s1');" in ts_code
    assert ts_code.count("const t = scoped(") == 1
    # both files stay up to date, and extracting again keeps the shared catalog whole
    assert engine.status("extract", "components/chat/empty-state/empty-state.component.ts") == "ok"
    assert engine.status("inject", "components/chat/empty-state/empty-state.component.html") == "ok"
    engine.run("extract", mode="all")
    assert catalog.read_text(encoding="utf-8").count("@[") == 3


def test_template_variables_that_hide_the_lookup(tmp_path):
    profile = _profile(tmp_path)
    assert inj.template_shadows(profile, "@for (t of tools; track t) { {{ t }} }") == "t"
    assert inj.template_shadows(profile, "@let t = x;") == "t"
    assert inj.template_shadows(profile, "@for (tool of tools; track tool) { {{ t('a.b') }} }") is None


class _FirstOnlyThenAll:
    """Picks one candidate in the first answer, every candidate in the next (the sweep)."""
    def __init__(self):
        self.calls = 0

    def __call__(self, messages, system=None, **kwargs):
        self.calls += 1
        body = messages[-1]["content"].split("CANDIDATES:", 1)[-1]
        numbers = re.findall(r"^@\[(\d+)\]", body, re.M)
        if self.calls == 1:
            numbers = numbers[:1]
        return "\n\n".join(f"@[label.c{self.calls}_{n}]\n{n}" for n in numbers)


def test_sweep_asks_again_for_left_out_candidates(tmp_path):
    folder = tmp_path / "src"
    folder.mkdir()
    (folder / "page.html").write_text("<p>First text</p><p>Second text</p><p>Third text</p>\n", encoding="utf-8")
    profile = _profile(tmp_path, templates={})
    model = _FirstOnlyThenAll()
    engine = LocalizeEngine(profile, llm_call=model)
    entry = engine.extract_file("page.html")
    assert model.calls == 2 and entry["keys"] == 3


def test_edges_of_single_quoted_strings_keep_single_quotes(tmp_path):
    profile = _profile(tmp_path)
    item = Item(key="label.collapse", text="Collapse", source="'Collapse '", trail=" ")
    assert inj.lookup_expression(profile, item) == "(t('label.collapse') + ' ')"


def test_helper_after_a_multiline_import_without_trailing_comma(tmp_path):
    profile = _profile(tmp_path)
    code = "import {\n  A,\n  B\n} from '@angular/core';\nimport { C } from './c';\n\n@Component({})\nexport class X {}\n"
    out = inj.insert_helper(profile, code, "x", rel="components/x.ts")
    assert out.index("} from '@angular/core';") < out.index("import { C }") < out.index("import { scoped }") \
        < out.index("const t = scoped('x');") < out.index("@Component")


INLINE = """import { Component } from '@angular/core';

@Component({
  selector: 'app-dialog',
  template: `
    <h3>Delete {{ name() }}?</h3>
    <button title="Close (Esc)" (click)="onCancel()">Cancel</button>
    <span>{{ busy() ? 'Deleting…' : 'Delete project' }}</span>
  `,
  styles: `.a { color: red; }`,
})
export class Dialog {
  label = 'Cancel';
  onCancel(): void {}
}
"""


def test_inline_template_end_to_end(tmp_path):
    folder = tmp_path / "src" / "components"
    folder.mkdir(parents=True)
    (tmp_path / "src" / "i18n").mkdir()
    (tmp_path / "src" / "i18n" / "i18n.ts").write_text("export function scoped() {}\n", encoding="utf-8")
    ts = folder / "dialog.ts"
    ts.write_text(INLINE, encoding="utf-8")
    profile = _profile(tmp_path, exclude=["i18n/*"])
    literals = [lit for lit in __import__("ai.modules.localize.extract", fromlist=["x"]).index_literals(
        profile, INLINE, "ts") if lit.markup]
    assert [lit.source for lit in literals] == ["Delete {{ name() }}?", 'title="Close (Esc)"', "Cancel"]
    assert all(INLINE[lit.start:lit.start + len(lit.source)] == lit.source for lit in literals)
    engine = LocalizeEngine(profile, llm_call=_PickAll())
    engine.run("extract")
    engine.run("inject")
    code = ts.read_text(encoding="utf-8")
    assert "<h3>{{ t('s.s1', { name: name() }) }}</h3>" in code
    assert "[title]=\"t('s.s2')\"" in code and ">{{ t('s.s3') }}</button>" in code
    assert "busy() ? t('s.s4') : t('s.s5')" in code
    # the bare template text "Cancel" is not looked for in the code: names stay, literals have their own key
    assert '(click)="onCancel()"' in code and "onCancel(): void {}" in code and "label = t('s.s" in code
    assert "const t = scoped('dialog');" in code and "  protected readonly t = t;\n" in code
    assert engine.status("inject", "components/dialog.ts") == "ok"


def test_inline_template_built_with_interpolation_is_code():
    from ai.modules.localize.extract import inline_templates
    assert inline_templates("x = { template: `<p>${title}</p>` };") == []
    assert inline_templates("x = { template: `<p>Hi</p>` };") == [(17, 26)]


def test_module_level_constants_with_functions_inside():
    code = ("export const PRIMITIVES = [\n  { name: 'Cube shape', make: () => new Cube('Inside arrow') },\n"
            "  { label() { return 'Method text'; }, f: function () { return 'Function text'; } },\n];\n"
            "export const make = (): string => 'Lazy text here';\nconst g = async () => { return 'Block text'; };\n")
    items = [Item(key=f"a.k{n}", text=t, source=f"'{t}'") for n, t in enumerate(
        ["Cube shape", "Inside arrow", "Method text", "Function text", "Lazy text here", "Block text"])]
    assert [i.text for i in inj.module_level_items(code, items)] == ["Cube shape"]


def _component(folder, name, imports="", body="", html=""):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.component.ts").write_text(
        f"import {{ Component }} from '@angular/core';\n{imports}\n@Component({{\n  selector: 'app-{name}',\n"
        f"  templateUrl: './{name}.component.html',\n}})\nexport class {name.title()}Component {{\n{body}}}\n",
        encoding="utf-8")
    (folder / f"{name}.component.html").write_text(html, encoding="utf-8")


def test_split_component_keeps_its_namespace_and_keys(tmp_path):
    """A localized component split in smaller ones: the parts keep looking keys up in the old
    namespace (an imported accessor, or their own helper for it), so extracting again keeps those
    keys in every language, adds the parts' new strings there, and inject adds no second helper."""
    (tmp_path / "src" / "i18n").mkdir(parents=True)
    (tmp_path / "src" / "i18n" / "i18n.ts").write_text("export function scoped() {}\n", encoding="utf-8")
    terrain = tmp_path / "src" / "components" / "terrain"
    _component(terrain, "terrain", html="<p>Sculpt the ground</p>\n<p>Paint the layers</p>\n")
    profile = _profile(tmp_path, exclude=["i18n/*"])
    engine = LocalizeEngine(profile, llm_call=_PickAll())
    engine.run("extract")
    engine.run("inject")
    en = tmp_path / "public" / "locales" / "en-EN" / "terrain.lang"
    pt = tmp_path / "public" / "locales" / "pt-PT" / "terrain.lang"
    pt.parent.mkdir(parents=True)
    pt.write_text(en.read_text(encoding="utf-8").replace("Sculpt", "PT Sculpt"), encoding="utf-8")
    keys = re.findall(r"t\('([\w.]+)'\)", (terrain / "terrain.component.html").read_text(encoding="utf-8"))
    assert len(keys) == 2

    # the split: the helper moves to a utils module, the texts to two parts
    (terrain / "terrain.utils.ts").write_text(
        "import { scoped } from '../../i18n/i18n';\n\nexport const t = scoped('terrain');\n", encoding="utf-8")
    _component(terrain, "terrain", imports="import { t } from './terrain.utils';\n",
               body="  protected readonly t = t;\n", html="<app-brush></app-brush>\n<app-bar></app-bar>\n")
    _component(terrain / "brush", "brush", imports="import { t } from '../terrain.utils';\n",
               body="  protected readonly t = t;\n",
               html=f"<p>{{{{ t('{keys[0]}') }}}}</p>\n<b>Brush size</b>\n")
    _component(terrain / "bar", "bar", imports="import { scoped } from '../../../i18n/i18n';\n"
               "const t = scoped('terrain');\n", body="  protected readonly t = t;\n",
               html=f"<p>{{{{ t('{keys[1]}') }}}}</p>\n<i>Undo last stroke</i>\n")
    assert engine.lookup_namespace("components/terrain/brush/brush.component.html") == "terrain"
    assert engine.lookup_namespace("components/terrain/bar/bar.component.html") == "terrain"

    engine.run("extract")
    catalog = parse_lang(en.read_text(encoding="utf-8"))
    assert set(keys) <= set(catalog)                                   # still used by the parts
    assert set(keys) <= set(parse_lang(pt.read_text(encoding="utf-8")))
    assert {"Brush size", "Undo last stroke"} <= set(catalog.values())
    assert not (en.parent / "terrain").exists()                        # no terrain/brush.lang

    engine.run("inject")
    brush_ts = (terrain / "brush" / "brush.component.ts").read_text(encoding="utf-8")
    bar_ts = (terrain / "bar" / "bar.component.ts").read_text(encoding="utf-8")
    assert "scoped(" not in brush_ts and brush_ts.count("protected readonly t = t;") == 1
    assert bar_ts.count("scoped('terrain')") == 1
    brush_html = (terrain / "brush" / "brush.component.html").read_text(encoding="utf-8")
    size_key = next(k for k, v in catalog.items() if v == "Brush size")
    assert f"t('{size_key}')" in brush_html
    assert engine.status("inject", "components/terrain/brush/brush.component.html") == "ok"


def test_helper_namespace_tolerates_spacing_and_quotes(tmp_path):
    engine = LocalizeEngine(_profile(tmp_path))
    assert engine._helper_namespace('export const t = scoped("a.b");') == "a.b"
    assert engine._helper_namespace("const t=scoped( 'x_y' );") == "x_y"
    assert engine._helper_namespace("foo('not.this');\nconst t = scoped('ns');") == "ns"


def test_keys_named_as_data_count_as_used(tmp_path):
    engine = LocalizeEngine(_profile(tmp_path))
    ts = "tabs = [{ id: 'sculpt', labelKey: 'button.sculpt' }];\nlabel = t(tab.labelKey);\nx = t('title.a');\n"
    assert engine._used_or_named("a.ts", ts) == {"button.sculpt", "title.a"}
    # a template expression is not a key named as data
    assert engine._used_or_named("a.html", '<input [value]="track.name">') == set()


def test_keys_read_through_data_files_and_prefixes_are_not_stale(tmp_path):
    """``tr(r.labelKey)`` with the keys in a helper-less data file next to it, and
    ``tr('label.' + axis)``: extracting the component again must not prune those keys."""
    (tmp_path / "src" / "i18n").mkdir(parents=True)
    (tmp_path / "src" / "i18n" / "i18n.ts").write_text("export function scoped() {}\n", encoding="utf-8")
    folder = tmp_path / "src" / "components" / "transform"
    _component(folder, "transform", imports="import { scoped } from '../../i18n/i18n';\n"
               "const t = scoped('transform');\n", body="  protected readonly t = t;\n",
               html="<span>{{ t(r.labelKey) }}</span><i>{{ t('label.' + axis) }}</i>\n")
    (folder / "transform.utils.ts").write_text(
        "export const ROWS = [{ row: 0, labelKey: 'title.position' }];\n", encoding="utf-8")
    engine = LocalizeEngine(_profile(tmp_path, exclude=["i18n/*"]))
    html = "components/transform/transform.component.html"
    code = engine.read(html)
    old = {"title.position", "label.x", "label.y", "title.gone"}
    assert engine._stale(html, code, "transform", old) == {"title.gone"}
