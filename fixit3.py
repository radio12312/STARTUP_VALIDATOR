import sys
import pathlib
content = pathlib.Path("tests/test_mvp_validation.py").read_text()
content = content.replace("config.get(\"state\", {})"), "config.state")
pathlib.Path("tests/test_mvp_validation.py").write_text(content)
print("Fixed")