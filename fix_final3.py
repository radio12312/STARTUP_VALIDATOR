import pathlib
t = pathlib.Path('tests/test_mvp_validation.py').read_text()
# Use line-by-line replacement to avoid escaping issues
lines = t.split('\n')
new_lines = []
for line in lines:
    if 'config.get( state, {})' in line:
        line = line.replace('config.get(state, {})', 'config.state')
    new_lines.append(line)
new_content = '\n'.join(new_lines)
pathlib.Path('tests/test_mvp_validation.py').write_text(new_content)
print('Fixed')
