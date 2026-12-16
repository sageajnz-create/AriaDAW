import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "runner"))
import ace_step_adapter as ace

st = ace.engine_status()
assert st["engine"] == "ace-step" and st["port"] == 8422
# In a bare checkout there is no binary/weights: status must say so
# honestly and generate() must refuse naming the blocker.
if not st["ready"]:
    assert st["missing"], st
    try:
        ace.generate()
        raise AssertionError("generate should refuse when not ready")
    except NotImplementedError as e:
        assert "not ready" in str(e)
print("ALL ACE-STEP DISCOVERY TESTS PASS")
