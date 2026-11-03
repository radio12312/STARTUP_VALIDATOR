import re
t = open('tests/test_mvp_validation.py').read()
t = t.replace('config.get(" state\, {})', 'config.state')
open('tests/test_mvp_validation.py', 'w').write(t)
print('Fixed')
