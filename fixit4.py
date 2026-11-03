import sys
import pathlib
path = pathlib.Path("tests/test_mvp_validation.py")
content = path.read_text()
content = content.replace("config.get(\"state\", {})"), "config.state")
path.write_text(content)
print("Fixed")