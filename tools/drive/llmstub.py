# -*- coding: utf-8 -*-
# MOD のモジュールの中の名前 llm だけを、ask が None を返す代わりに差し替える（試し用）。ARGS {"mod": フォルダ名, "off": bool}


def main(say):
    import types
    m = mod(ARGS["mod"])
    if ARGS.get("off"):
        orig = getattr(m, "_drive_llm", None)
        if orig is not None:
            m.llm = orig
            del m._drive_llm
        say("llm restored {}".format(orig is not None))
        return
    if not hasattr(m, "_drive_llm"):
        m._drive_llm = m.llm
    real = m._drive_llm
    stub = types.SimpleNamespace(**{k: getattr(real, k) for k in dir(real) if not k.startswith("__")})
    stub.ask = lambda *a, **k: None
    m.llm = stub
    say("llm stubbed in {}".format(ARGS["mod"]))
