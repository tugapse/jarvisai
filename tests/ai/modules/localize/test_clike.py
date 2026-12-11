import json

from ai.modules.localize import clike_literals as cl
from ai.modules.localize import inject as inj
from ai.modules.localize import python_literals as pl
from ai.modules.localize.engine import LocalizeEngine
from ai.modules.localize.extract import Item, index_literals
from ai.modules.localize.profile import LocaleProfile

RUST = r'''
use std::fs;

// println!("Not this one, a comment");
fn list(count: usize, name: &str) {
    /* "nor this" */
    println!("Total projects found: {}", count);
    println!("Hello {name}, {:?} left", count);
    log_info("Found build.sh. Executing...");
    let raw = r#"raw "text" here"#;
    let c = 'x';
    debug!("Debug only, skipped");
    eprintln!("\nDone.\n");
}
'''


def _texts(literals):
    return [pl.render(lit, {})[0] for lit in literals]


def test_rust_literals_and_format_calls():
    calls = [cl.FormatCall(names=["println!", "eprintln!"])]
    literals = cl.index(RUST, "rs", ["debug!"], calls)
    texts = _texts(literals)
    assert "Total projects found: {count}" in texts
    assert "Hello {name}, {value1} left" in texts
    assert "Found build.sh. Executing..." in texts
    assert "\nDone.\n" in texts
    assert 'raw "text" here' in texts                         # raw strings may be text too
    assert not any("comment" in t or "nor this" in t or "Debug only" in t for t in texts)
    total = next(lit for lit in literals if lit.template.startswith("Total"))
    assert total.source == '"Total projects found: {}", count' and total.wrap and total.function == "list"
    debug = next(lit for lit in literals if "left" in lit.template)
    assert debug.exprs == ["name", 'format!("{:?}", count)']


def test_typescript_and_csharp_interpolation():
    ts = "const a = `Saved ${files.length} files`;\nconst b = 'It\\'s done';\nconsole.log(\"skip me now\");\n"
    texts = _texts(cl.index(ts, "ts", ["console.log"]))
    assert texts == ["Saved {length} files", "It's done"]
    cs = 'var m = $"Hello {user.Name}, {{braces}} {count:N0}";\nvar v = @"C:\\path ""quoted""";\n'
    literals = cl.index(cs, "cs")
    assert pl.render(literals[0], {})[0] == "Hello {Name}, {{braces}} {count:N0}"
    assert literals[1].template == 'C:\\path "quoted"'


def _rust_profile(tmp_path, **extra):
    data = {
        "src": "src", "ext": ["rs"], "catalog": {"dir": "locales"}, "languages": [],
        "accessor": {"plain": '_t("{key}")', "with_args": '_tf("{key}", &[{args}])',
                     "arg": '("{name}", ({expr}).to_string())', "edges": '&format!("{lead}{}{trail}", {lookup})'},
        "helper": {"detect": "fn _t(", "import": "mod i18n;",
                   "code": 'fn _t(key: &str) -> &\'static str { i18n::t(&format!("{namespace}.{}", key)) }'},
        "rules": {"format_calls": [{"names": ["println!"], "wrap": '"{lead}{}{trail}", {lookup}'}]},
    }
    data.update(extra)
    (tmp_path / ".agents").mkdir(exist_ok=True)
    (tmp_path / ".agents" / "locale.json").write_text(json.dumps(data), encoding="utf-8")
    return LocaleProfile.load(str(tmp_path))


def test_rust_lookup_expressions(tmp_path):
    profile = _rust_profile(tmp_path)
    wrapped = Item(key="status.total", text="Total: {count}", source='"\\nTotal: {}", count',
                   placeholders={"count": "count"}, lead="\n", wrap='"{lead}{}{trail}", {lookup}')
    assert inj.lookup_expression(profile, wrapped) == '"\\n{}", _tf("status.total", &[("count", (count).to_string())])'
    edged = Item(key="question.sure", text="Sure?", source='"Sure? "', trail=" ")
    assert inj.lookup_expression(profile, edged) == '&format!("{} ", _t("question.sure"))'
    assert inj.used_keys(profile, '_t("a.b"); _tf("c.d", &[])') == ["a.b", "c.d"]


def test_helper_after_the_use_lines(tmp_path):
    profile = _rust_profile(tmp_path)
    code = "//! Docs\nuse std::fs;\nuse std::io::{self,\n    Write};\n\nfn main() {}\n"
    out = inj.insert_helper(profile, code, "main")
    assert out.index("Write};") < out.index("mod i18n;") < out.index("fn _t(") < out.index("fn main()")


class _PickAll:
    def __call__(self, messages, system=None, **kwargs):
        import re
        body = messages[-1]["content"].split("CANDIDATES:", 1)[-1]
        return "\n\n".join(f"@[status.s{n}]\n{n}" for n in re.findall(r"^@\[(\d+)\]", body, re.M))


def test_rust_end_to_end_and_the_check_command(tmp_path):
    (tmp_path / "src").mkdir()
    main = tmp_path / "src" / "main.rs"
    main.write_text('use std::fs;\n\nfn main() {\n    println!("Total projects found: {}", 3);\n}\n', encoding="utf-8")
    profile = _rust_profile(tmp_path, checks={"inject": "false"})
    engine = LocalizeEngine(profile, llm_call=_PickAll())
    engine.run("extract")
    assert index_literals(profile, main.read_text(encoding="utf-8"), "rs")
    report = engine.run("inject")
    assert report["results"][0]["status"] == "error" and "'false' failed" in report["results"][0]["error"]
    assert "_tf(" not in main.read_text(encoding="utf-8")         # put back when the check fails
    profile.check_inject = "true"
    engine.run("inject")
    code = main.read_text(encoding="utf-8")
    assert 'println!("{}", _tf("status.s1", &[("value1", (3).to_string())]));' in code
    assert "mod i18n;" in code


def test_compared_strings_are_values():
    ts = ("if (event.key === 'Enter' && 'Escape' !== k) {}\nswitch (s) { case 'idle': x = 'Shown text'; }\n"
          "const f = () => 'Arrow text';\nif (a == \"Loose\") {}\n")
    assert _texts(cl.index(ts, "ts")) == ["Shown text", "Arrow text"]


def test_skip_calls_through_optional_calls_and_generics():
    code = ("el.closest?.('input, select'); document.querySelector<HTMLInputElement>('.search input');\n"
            "pick<Map<string, A>, B>('not this'); if (a < b) show('Keep me'); x = y > (say('Also kept'));\n")
    texts = [lit.template for lit in cl.index(code, "ts", ["closest", "querySelector", "pick"])]
    assert texts == ["Keep me", "Also kept"]


def test_css_values_and_snippets_are_not_candidates():
    code = ("a('rgba(45, 226, 255, 0.9)'); b('#ffcc00'); c('translateX(10px) rotate(3deg)'.trim());\n"
            "d('pow(${1:x}, ${2:y})'); e('url(data:x)'); f('Move it (slowly).');\n")
    texts = [lit.template for lit in pl.candidates(cl.index(code, "ts"))]
    assert texts == ["Move it (slowly)."]


def test_regex_literals_hide_their_quotes():
    code = ("if (/[\\\\/<>:\"|?*]/.test(n)) return 'Names cannot contain these';\n"
            "const half = total / 2; const r = a / b / c; x = s.replace(/'/g, \"Quote's here\");\n")
    texts = [lit.template for lit in cl.index(code, "ts")]
    assert texts == ["Names cannot contain these", "Quote's here"]
